"""A holding draft's ✏️, ✅ and ❌ (D55): change it, save it, or drop it.

- `change_holding_draft` keeps the person's changes beside the draft as read (its
  `changes` column, as entry drafts do): the kind picked from buttons (one of the person's
  own too, D61), the amount, which holding an update is for, the description (A6), and
  the purchase price, date and yearly rate (set only here, never read from a message).
- `confirm_holding_draft` is a recorded request (`holding_confirm`). An update adds a
  dated amount to its holding and never rewrites one (AS6); a new holding is created with
  its first amount, at most 100 open (AS26). A double tap saves once.
- `discard_holding_draft` drops it.

What a change may be, and the checks it passes, are in changes.py.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import partial
from typing import TypedDict

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.api.holding_models import (
    HoldingDraftGoneResponse,
    HoldingDraftResponse,
    HoldingProblemResponse,
    HoldingSavedResponse,
    RecordedAnswer,
)
from ava.content.asset_tables import holding_amounts, holding_drafts, holdings
from ava.database.owner_scope import scope_to
from ava.holdings.changes import HoldingDraftChange, check_change, refit_unit
from ava.holdings.draft_types import HoldingDraft, HoldingDraftChanges
from ava.holdings.drafts import (
    MAX_HOLDINGS,
    assets_on_or_refuse,
    count_open,
    kept_on_update,
    shown_holding_draft,
)
from ava.holdings.kind_choice import CUSTOM_KIND, check_custom_kind, check_kind_side, kind_in_step
from ava.lists.change_problems import ChangeProblemError
from ava.lists.own_lists import take_turn
from ava.metadata.records import Owner
from ava.metadata.vocabulary import (
    HoldingKind,
    HoldingSide,
    OwnerKind,
    RefusalReason,
    RequestKind,
    StepKind,
)
from ava.request.gates import Admission, RefusedError
from ava.request.owners import owner_home_currency, owner_now
from ava.request.recorded import Gate, recorded_request
from ava.request.recording import Recorder

HOLDINGS_TURN = "holdings"  # the take_turn key for adding a person's holdings (AS26)


class HoldingFields(TypedDict):
    """A holding's optional details as a save writes them (`_holding_fields`)."""

    description: str | None
    purchase_price_minor: int | None
    purchase_currency: str | None
    purchase_on: date | None
    yearly_rate_bps: int | None


@dataclass(frozen=True)
class DatedAmount:
    """A new row of holding_amounts: one holding's amount on a day."""

    holding_id: uuid.UUID
    user_id: uuid.UUID
    on_day: date
    amount_minor: int  # minor units of the holding's unit (src/ava/holdings/asset_units.py)


async def _locked_draft(
    connection: AsyncConnection, user_id: uuid.UUID, draft_id: uuid.UUID
) -> HoldingDraft | None:
    await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
    theirs = (holding_drafts.c.draft_id == draft_id, holding_drafts.c.user_id == user_id)
    query = select(holding_drafts).where(*theirs).with_for_update()
    row = (await connection.execute(query)).mappings().first()
    return HoldingDraft(**row) if row is not None else None


async def change_holding_draft(
    engine: AsyncEngine, user_id: uuid.UUID, draft_id: uuid.UUID, change: HoldingDraftChange
) -> HoldingDraftResponse | None:
    """The draft as it now reads; None when it's gone or not theirs."""
    async with engine.begin() as connection:
        row = await _locked_draft(connection, user_id, draft_id)
        if row is None:
            return None
        earlier: HoldingDraftChanges = row.get("changes") or {}
        sent: HoldingDraftChanges = change.as_json()
        if change.holding_id is not None and change.kind is None and change.custom_kind_id is None:
            # Which holding an update is for: its card starts from that holding's kind.
            kept = await kept_on_update(connection, user_id, change.holding_id)
            sent = {**kept, **sent}
        both: HoldingDraftChanges = {**earlier, **sent}
        changes: HoldingDraftChanges = {**both, **kind_in_step(both.get(CUSTOM_KIND), sent)}
        home = await owner_home_currency(connection, Admission(None, None, user_id, None))
        changes.update(refit_unit({**row, **changes}, str(home)))
        merged: HoldingDraft = {**row, **changes}
        check_change(change, merged)
        custom_kind_id = merged.get(CUSTOM_KIND)
        if custom_kind_id is not None:
            await check_custom_kind(
                connection, user_id, custom_kind_id, merged["side"], merged["unit"]
            )
        await connection.execute(
            update(holding_drafts)
            .where(holding_drafts.c.draft_id == draft_id)
            .values(changes=changes)
        )
        return await shown_holding_draft(connection, {**row, "changes": changes})


@dataclass(frozen=True)
class ConfirmRequest:
    admission: Admission
    draft_id: uuid.UUID


def _final(row: HoldingDraft) -> tuple[HoldingDraft, int]:
    """The draft with its changes over it, and its amount; refused while it needs either."""
    merged: HoldingDraft = {**row, **(row.get("changes") or {})}
    kind = merged.get("kind")
    if kind is None:
        raise ChangeProblemError("needs_kind")
    amount_minor = merged.get("amount_minor")
    if amount_minor is None:
        raise ChangeProblemError("needs_amount")
    if merged.get("holding_id") is None:  # an update keeps its holding's side
        check_kind_side(HoldingKind(kind), HoldingSide(merged["side"]))
    return merged, amount_minor


def _holding_fields(merged: HoldingDraft) -> HoldingFields:
    purchase_on = merged.get("purchase_on")
    return {
        "description": merged.get("description"),
        "purchase_price_minor": merged.get("purchase_price_minor"),
        "purchase_currency": merged.get("purchase_currency"),
        "purchase_on": date.fromisoformat(purchase_on)
        if isinstance(purchase_on, str)
        else purchase_on,
        "yearly_rate_bps": merged.get("yearly_rate_bps"),
    }


def _as_uuid(value: object | None) -> uuid.UUID | None:
    """A draft keeps its changes as JSON, so an id comes back as text."""
    return None if value is None else uuid.UUID(str(value))


async def insert_holding(
    connection: AsyncConnection, merged: HoldingDraft, now: datetime
) -> uuid.UUID:
    """A new holding, refused past 100 open ones (AS26); its first amount is the caller's.
    Adds take turns per person, or a ✅ and the web's Add form at 99 would both count 99."""
    await take_turn(connection, HOLDINGS_TURN, merged["user_id"])
    if await count_open(connection, merged["user_id"]) >= MAX_HOLDINGS:
        raise RefusedError(RefusalReason.TOO_MANY_HOLDINGS)
    holding_id = uuid.uuid4()
    await connection.execute(
        holdings.insert().values(
            holding_id=holding_id,
            user_id=merged["user_id"],
            side=merged["side"],
            kind=merged["kind"],
            name=merged["name"],
            unit=merged["unit"],
            custom_kind_id=_as_uuid(merged.get(CUSTOM_KIND)),
            added_on=merged["on_day"],
            created_at=now,
            **_holding_fields(merged),
        )
    )
    return holding_id


async def _updated_holding(
    connection: AsyncConnection, merged: HoldingDraft, picked: HoldingDraftChanges
) -> uuid.UUID:
    """The holding's id, refused when it's gone or counted in another unit: a name match
    doesn't make "aset antam 3jt" grams, and 3,000,000 added as mg would be 3 kg of gold.
    A kind picked on the card (`picked`, the draft's changes) is saved, as the card shows it."""
    holding_id = uuid.UUID(str(merged.get("holding_id")))
    unit = await connection.scalar(
        select(holdings.c.unit).where(
            holdings.c.holding_id == holding_id,
            holdings.c.user_id == merged["user_id"],
            holdings.c.closed_on.is_(None),
        )
    )
    if unit is None:
        raise ChangeProblemError("holding_gone")
    if unit != merged["unit"]:
        raise ChangeProblemError("unit_not_for_holding")
    fields: dict[str, object] = {
        key: value for key, value in _holding_fields(merged).items() if value is not None
    }
    if "kind" in picked or CUSTOM_KIND in picked:
        fields |= {"kind": merged["kind"], "custom_kind_id": _as_uuid(merged.get(CUSTOM_KIND))}
    if fields:
        await connection.execute(
            update(holdings).where(holdings.c.holding_id == holding_id).values(**fields)
        )
    return holding_id


async def insert_amount(
    connection: AsyncConnection, amount: DatedAmount, request_id: uuid.UUID, now: datetime
) -> None:
    """A new dated amount, never overwriting one (AS6), kept with the request that saved it."""
    await connection.execute(
        holding_amounts.insert().values(
            amount_id=uuid.uuid4(),
            holding_id=amount.holding_id,
            user_id=amount.user_id,
            on_day=amount.on_day,
            amount_minor=amount.amount_minor,
            request_id=request_id,
            created_at=now,
        )
    )


async def _save(
    connection: AsyncConnection, recorder: Recorder, request: ConfirmRequest
) -> RecordedAnswer:
    await assets_on_or_refuse(connection, request.admission)
    row = await _locked_draft(connection, request.admission.user_id, request.draft_id)
    if row is None:
        # Already saved or dropped: a double tap saves once.
        return HoldingDraftGoneResponse(status="gone").model_dump(mode="json")
    # The day of the ✅, not of the message: a holding counts from the day it's added, so a
    # draft confirmed after midnight (or days later) mustn't back-date it (AS13).
    today = (await owner_now(connection, request.admission.user_id)).date()
    final, amount_minor = _final(row)
    merged: HoldingDraft = {**final, "on_day": today}
    now = datetime.now(UTC)
    with recorder.step(StepKind.STORE):
        is_update = merged.get("holding_id") is not None
        holding_id = await (
            _updated_holding(connection, merged, row.get("changes") or {})
            if is_update
            else insert_holding(connection, merged, now)
        )
        amount = DatedAmount(holding_id, merged["user_id"], today, amount_minor)
        await insert_amount(connection, amount, recorder.request_id, now)
        await connection.execute(
            delete(holding_drafts).where(holding_drafts.c.draft_id == request.draft_id)
        )
    saved = HoldingSavedResponse(status="saved", holding_id=str(holding_id), is_update=is_update)
    return saved.model_dump(mode="json")


async def confirm_holding_draft(
    engine: AsyncEngine, request: ConfirmRequest, caller_key: str, *, starts_on: date | None
) -> RecordedAnswer:
    recorder = Recorder(request.admission.user_id, None, RequestKind.HOLDING_CONFIRM)
    work = partial(_save, request=request)
    try:
        return await recorded_request(
            engine, Gate(request.admission, caller_key, starts_on), recorder, work
        )
    except ChangeProblemError as problem:
        return HoldingProblemResponse(status="problem", reason=problem.reason).model_dump(
            mode="json"
        )


async def discard_holding_draft(
    engine: AsyncEngine, user_id: uuid.UUID, draft_id: uuid.UUID
) -> bool:
    async with engine.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        dropped = await connection.execute(
            delete(holding_drafts)
            .where(holding_drafts.c.draft_id == draft_id, holding_drafts.c.user_id == user_id)
            .returning(holding_drafts.c.draft_id)
        )
        return dropped.first() is not None
