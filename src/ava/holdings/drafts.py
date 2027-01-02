"""Holdings from a message (D55, AS7): the rules draft it, the person confirms it with ✅.

`draft_holding` is a recorded request (`holding_draft`), like an entry's draft: the gates
admit it, and then, for a person with assets switched on, the holding reader
(src/ava/parsing/holdings.py) reads the message in their home currency. A name matching
one open holding makes an update draft (old → new); matching several, the person picks
which; matching none, a new holding (at most 100, AS26). A card or account number is
refused and nothing is stored. Drafts share the entries' limit of 30 per 10 minutes. The
person's own kinds' names (D61) are read as holding words; one found goes in the draft's
changes as `custom_kind_id`, as if picked from the buttons.

Confirming, changing and discarding a draft are in src/ava/holdings/confirm.py, and the
draft's shapes in draft_types.py.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import partial
from typing import Literal

from sqlalchemy import RowMapping, func, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.api.holding_models import (
    DraftNotReadResponse,
    HoldingChoiceResponse,
    HoldingDraftReadResponse,
    HoldingDraftResponse,
    RecordedAnswer,
)
from ava.content.asset_tables import holding_drafts, holdings
from ava.holdings.custom_holding_kinds import LIST_NAME, CustomKind, kind_rows
from ava.holdings.draft_types import HoldingDraft, HoldingDraftChanges
from ava.holdings.kind_choice import CUSTOM_KIND, kind_name
from ava.holdings.worth import newest_amount
from ava.holdings.worth_store import is_switched_on, load_holdings
from ava.limits.rate_limits import PersonLimits
from ava.lists.own_lists import take_turn
from ava.metadata.vocabulary import (
    Feature,
    HoldingKind,
    HoldingSide,
    RefusalReason,
    RequestKind,
    StepKind,
)
from ava.parsing.holdings import ASK_KIND, HoldingRead, OwnKinds, read_holding
from ava.parsing.identifiers import holding_text_is_sensitive
from ava.parsing.several_holdings import separate_holdings
from ava.request.gates import Admission, RefusedError
from ava.request.owners import owner_home_currency, owner_now
from ava.request.recorded import Gate, recorded_request
from ava.request.recording import Recorder

MAX_HOLDINGS = 100  # open holdings per person (AS26)
# What an update's card starts from: the holding's own kind and description, not the
# reader's guess from the message, which may find no kind ("aset BBCA 30jt").
KEPT_ON_UPDATE = (holdings.c.kind, holdings.c.custom_kind_id, holdings.c.description)
# What a draft must have before ✅ saves it; the card asks for each one missing.
type NeededField = Literal["kind", "amount_minor"]
NEEDED_BEFORE_SAVING: tuple[NeededField, ...] = ("kind", "amount_minor")


@dataclass(frozen=True)
class OpenHolding:
    """One of the person's open holdings, as a message's name is matched against them."""

    holding_id: uuid.UUID
    name: str
    unit: str
    kept: HoldingDraftChanges  # what an update of it starts from (KEPT_ON_UPDATE)


@dataclass(frozen=True)
class HoldingDraftRequest:
    admission: Admission
    text: str


async def assets_on_or_refuse(connection: AsyncConnection, admission: Admission) -> None:
    """Holdings are a person's own (no business ledgers yet) and need the switch on (AS16)."""
    is_personal = admission.business_id is None
    if not is_personal or not await is_switched_on(connection, admission.user_id, Feature.ASSETS):
        raise RefusedError(RefusalReason.ASSETS_OFF)


def _kept(holding: RowMapping) -> HoldingDraftChanges:
    custom_kind_id = holding["custom_kind_id"]
    return {
        "kind": str(holding["kind"]),
        CUSTOM_KIND: None if custom_kind_id is None else str(custom_kind_id),
        "description": holding["description"],
    }


async def open_holdings(connection: AsyncConnection, user_id: uuid.UUID) -> list[OpenHolding]:
    rows = await connection.execute(
        select(*KEPT_ON_UPDATE, holdings.c.holding_id, holdings.c.name, holdings.c.unit).where(
            holdings.c.user_id == user_id, holdings.c.closed_on.is_(None)
        )
    )
    return [
        OpenHolding(row["holding_id"], row["name"], row["unit"], _kept(row))
        for row in rows.mappings()
    ]


def _same_name(first: str, second: str) -> bool:
    return " ".join(first.lower().split()) == " ".join(second.lower().split())


async def kept_on_update(
    connection: AsyncConnection, user_id: uuid.UUID, holding_id: uuid.UUID
) -> HoldingDraftChanges:
    """The holding's kind, own kind and description, as an update's draft starts from;
    nothing for a holding that's gone or not theirs (the ✅ then says it's gone)."""
    found = await connection.execute(
        select(*KEPT_ON_UPDATE).where(
            holdings.c.holding_id == holding_id, holdings.c.user_id == user_id
        )
    )
    row = found.mappings().one_or_none()
    return {} if row is None else _kept(row)


async def _amount_now(
    connection: AsyncConnection, user_id: uuid.UUID, holding_id: uuid.UUID
) -> int | None:
    """What the card shows beside the new amount: for a loan, what is left after its payments.
    None when no such holding is theirs."""
    found = await load_holdings(connection, user_id, only=holding_id)
    return newest_amount(found[0]) if found else None


def _draft_row(
    read: HoldingRead, admission: Admission, today: date, holding_id: uuid.UUID | None
) -> HoldingDraft:
    has_letters = any(character.isalpha() for character in read.name)
    return {
        "draft_id": uuid.uuid4(),
        "user_id": admission.user_id,
        "holding_id": holding_id,
        "side": read.side,
        "kind": read.kind,
        "name": read.name if has_letters else read.unit,  # "$300" is named by its currency
        "unit": read.unit,
        "amount_minor": read.amount_minor,
        "amount_choices": None,
        "on_day": today,
    }


async def shown_holding_draft(
    connection: AsyncConnection, row: HoldingDraft
) -> HoldingDraftResponse:
    """The card's content: the draft with the person's changes, and what it still needs."""
    changes: HoldingDraftChanges = row.get("changes") or {}
    merged: HoldingDraft = {**row, **changes}
    holding_id = merged.get("holding_id")
    previous = (
        await _amount_now(connection, merged["user_id"], uuid.UUID(str(holding_id)))
        if holding_id
        else None
    )
    needs: list[NeededField] = [
        field for field in NEEDED_BEFORE_SAVING if merged.get(field) is None
    ]
    custom_kind_id = merged.get(CUSTOM_KIND)
    kind = merged.get("kind")
    return HoldingDraftResponse(
        status="draft",
        draft_id=str(merged.get("draft_id")),
        holding_id=str(holding_id) if holding_id else None,
        side=HoldingSide(merged["side"]),
        kind=HoldingKind(kind) if kind else None,
        custom_kind_id=None if custom_kind_id is None else str(custom_kind_id),
        custom_kind_name=await kind_name(connection, merged["user_id"], custom_kind_id),
        name=merged["name"],
        description=merged.get("description"),
        unit=merged["unit"],
        amount_minor=merged.get("amount_minor"),
        previous_amount_minor=previous,
        on_day=merged["on_day"],
        needs=needs,
    )


def _names_and_sides(own: list[CustomKind]) -> OwnKinds:
    return tuple((kind.name, kind.side) for kind in own)


def _guessed_kind(read: HoldingRead, own: list[CustomKind]) -> HoldingDraftChanges | None:
    """The person's own kind the reader found, as the draft's changes; None for none."""
    found = [kind.kind_id for kind in own if kind.name == read.custom_kind]
    return {CUSTOM_KIND: str(found[0])} if found else None


async def store_holding_draft(
    connection: AsyncConnection, recorder: Recorder, row: HoldingDraft
) -> HoldingDraftResponse:
    with recorder.step(StepKind.STORE):
        await connection.execute(
            holding_drafts.insert().values(
                **row, request_id=recorder.request_id, created_at=datetime.now(UTC)
            )
        )
    return await shown_holding_draft(connection, row)


async def _matching(
    connection: AsyncConnection, user_id: uuid.UUID, name: str
) -> tuple[list[OpenHolding], int]:
    """The open holdings with this name, and how many are open in all."""
    owned = await open_holdings(connection, user_id)
    return [holding for holding in owned if _same_name(holding.name, name)], len(owned)


async def _read(
    connection: AsyncConnection,
    recorder: Recorder,
    request: HoldingDraftRequest,
    limits: PersonLimits | None,
) -> RecordedAnswer:
    await assets_on_or_refuse(connection, request.admission)
    with recorder.step(StepKind.PARSE):
        if holding_text_is_sensitive(request.text):
            # Never stored, not even as a draft.
            return DraftNotReadResponse(status="sensitive_number").model_dump(mode="json")
        home = await owner_home_currency(connection, request.admission)
        # The kinds' turn first: a kind's deletion under way finishes before they're read,
        # and one starting later waits for this draft and forgets the kind in it. Without
        # it, a draft could name a kind just deleted, and its ✅ would fail (no such kind).
        await take_turn(connection, LIST_NAME, request.admission.user_id)
        own = await kind_rows(connection, request.admission.user_id)
        names = _names_and_sides(own)
        first, *left_out = separate_holdings(request.text, home.value, names)
        read = read_holding(first, home.value, names)
    if read is None or read == ASK_KIND:
        status = "not_a_holding" if read is None else "ask_kind"
        return DraftNotReadResponse(status=status).model_dump(mode="json")
    if limits is not None:
        await limits.admit_entry(request.admission.user_id)
    matches, open_count = await _matching(connection, request.admission.user_id, read.name)
    if not matches and open_count >= MAX_HOLDINGS:
        raise RefusedError(RefusalReason.TOO_MANY_HOLDINGS)
    today = (await owner_now(connection, request.admission.user_id)).date()
    holding_id = matches[0].holding_id if len(matches) == 1 else None
    row = _draft_row(read, request.admission, today, holding_id)
    changes = matches[0].kept if holding_id else _guessed_kind(read, own)
    shown = await store_holding_draft(connection, recorder, {**row, "changes": changes})
    choices = [
        HoldingChoiceResponse(holding_id=str(match.holding_id), name=match.name)
        for match in matches
    ]
    which_holding = choices if len(matches) > 1 else []
    answer = HoldingDraftReadResponse(
        **shown.model_dump(), which_holding=which_holding, left_out=left_out
    )
    return answer.model_dump(mode="json")


async def draft_holding(
    engine: AsyncEngine,
    request: HoldingDraftRequest,
    caller_key: str,
    limits: PersonLimits | None,
    *,
    starts_on: date | None,
) -> RecordedAnswer:
    recorder = Recorder(request.admission.user_id, None, RequestKind.HOLDING_DRAFT)
    work = partial(_read, request=request, limits=limits)
    return await recorded_request(
        engine, Gate(request.admission, caller_key, starts_on), recorder, work
    )


async def count_open(connection: AsyncConnection, user_id: uuid.UUID) -> int:
    return (
        await connection.scalar(
            select(func.count())
            .select_from(holdings)
            .where(holdings.c.user_id == user_id, holdings.c.closed_on.is_(None))
        )
        or 0
    )
