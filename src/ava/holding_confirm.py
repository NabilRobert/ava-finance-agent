"""A holding draft's ✏️, ✅ and ❌ (D55): change it, save it, or drop it.

- `change_holding_draft` keeps the person's changes beside the draft as read (its
  `changes` column, as entry drafts do): the kind picked from buttons, the amount, which
  holding an update is for, and the purchase price, date and yearly rate (set only here,
  never read from a message).
- `confirm_holding_draft` is a recorded request (`holding_confirm`). An update adds a
  dated amount to its holding and never rewrites one (AS6); a new holding is created with
  its first amount, at most 100 open (AS26). A double tap saves once.
- `discard_holding_draft` drops it.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import partial
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.asset_units import CURRENCY_DIGITS, GOLD, SILVER, UNITS
from ava.content.asset_tables import MAX_YEARLY_RATE_BPS, holding_amounts, holding_drafts, holdings
from ava.gates import Admission, RefusedError
from ava.holding_drafts import MAX_HOLDINGS, assets_on_or_refuse, count_open, shown_holding_draft
from ava.metadata.records import Owner
from ava.metadata.vocabulary import (
    HoldingKind,
    HoldingSide,
    OwnerKind,
    RefusalReason,
    RequestKind,
    StepKind,
)
from ava.owner_scope import scope_to
from ava.parsing.sensitive import looks_sensitive
from ava.recorded import Gate, recorded_request
from ava.recording import Recorder

UNIT_OF_KIND = {HoldingKind.GOLD: GOLD, HoldingKind.SILVER: SILVER}


class HoldingDraftChange(BaseModel):
    """What ✏️ or a button may change. Each field left out stays as it was."""

    kind: HoldingKind | None = None
    side: HoldingSide | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    unit: str | None = None
    amount_minor: int | None = Field(default=None, ge=0)
    holding_id: uuid.UUID | None = None  # which holding an update is for
    purchase_price_minor: int | None = Field(default=None, ge=0)
    purchase_currency: str | None = None
    purchase_on: date | None = None
    yearly_rate_bps: int | None = Field(
        default=None, ge=-MAX_YEARLY_RATE_BPS, le=MAX_YEARLY_RATE_BPS
    )

    def as_json(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=True)


class ChangeProblemError(Exception):
    """A change Yosan won't keep; `reason` tells the front end what to say."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def check_change(change: HoldingDraftChange, merged: dict[str, Any]) -> None:
    """The checks every holding change passes, from a draft or the web (slice A3)."""
    if change.name is not None and looks_sensitive(change.name):
        raise ChangeProblemError("sensitive_number")
    for unit in (change.unit, change.purchase_currency):
        if unit is not None and unit not in (UNITS if unit == change.unit else CURRENCY_DIGITS):
            raise ChangeProblemError("unknown_unit")
    kind = merged.get("kind")
    if change.yearly_rate_bps is not None and kind in {"gold", "silver", "foreign_currency"}:
        raise ChangeProblemError("rate_on_a_priced_holding")  # a fetched price already moves


async def _locked_draft(
    connection: AsyncConnection, user_id: uuid.UUID, draft_id: uuid.UUID
) -> dict[str, Any] | None:
    await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
    row = (
        (
            await connection.execute(
                select(holding_drafts)
                .where(holding_drafts.c.draft_id == draft_id, holding_drafts.c.user_id == user_id)
                .with_for_update()
            )
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


async def change_holding_draft(
    engine: AsyncEngine, user_id: uuid.UUID, draft_id: uuid.UUID, change: HoldingDraftChange
) -> dict[str, Any] | None:
    """The draft as it now reads; None when it's gone or not theirs."""
    async with engine.begin() as connection:
        row = await _locked_draft(connection, user_id, draft_id)
        if row is None:
            return None
        earlier: dict[str, Any] = row["changes"] or {}
        changes: dict[str, Any] = {**earlier, **change.as_json()}
        check_change(change, {**row, **changes})
        picked = changes.get("kind", row["kind"])  # None until the person picks a kind
        metal_unit = UNIT_OF_KIND.get(HoldingKind(picked)) if picked else None
        if metal_unit is not None:  # picking gold or silver sets its unit
            changes["unit"] = metal_unit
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


def _final(row: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = {**row, **(row["changes"] or {})}
    if merged.get("kind") is None:
        raise ChangeProblemError("needs_kind")
    if merged.get("amount_minor") is None:
        raise ChangeProblemError("needs_amount")
    return merged


def _holding_fields(merged: dict[str, Any]) -> dict[str, Any]:
    purchase_on = merged.get("purchase_on")
    return {
        "purchase_price_minor": merged.get("purchase_price_minor"),
        "purchase_currency": merged.get("purchase_currency"),
        "purchase_on": date.fromisoformat(purchase_on)
        if isinstance(purchase_on, str)
        else purchase_on,
        "yearly_rate_bps": merged.get("yearly_rate_bps"),
    }


async def insert_holding(
    connection: AsyncConnection, merged: dict[str, Any], now: datetime
) -> uuid.UUID:
    """A new holding, refused past 100 open ones (AS26); its first amount is the caller's."""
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
            added_on=merged["on_day"],
            created_at=now,
            **_holding_fields(merged),
        )
    )
    return holding_id


async def _updated_holding(connection: AsyncConnection, merged: dict[str, Any]) -> uuid.UUID:
    holding_id = uuid.UUID(str(merged["holding_id"]))
    exists = await connection.scalar(
        select(holdings.c.holding_id).where(
            holdings.c.holding_id == holding_id,
            holdings.c.user_id == merged["user_id"],
            holdings.c.closed_on.is_(None),
        )
    )
    if exists is None:
        raise ChangeProblemError("holding_gone")
    fields = {key: value for key, value in _holding_fields(merged).items() if value is not None}
    if fields:
        await connection.execute(
            update(holdings).where(holdings.c.holding_id == holding_id).values(**fields)
        )
    return holding_id


async def insert_amount(
    connection: AsyncConnection, merged: dict[str, Any], request_id: uuid.UUID, now: datetime
) -> None:
    """A new dated amount, never overwriting one (AS6), kept with the request that saved it."""
    await connection.execute(
        holding_amounts.insert().values(
            amount_id=uuid.uuid4(),
            holding_id=merged["holding_id"],
            user_id=merged["user_id"],
            on_day=merged["on_day"],
            amount_minor=merged["amount_minor"],
            request_id=request_id,
            created_at=now,
        )
    )


async def _save(
    connection: AsyncConnection, recorder: Recorder, request: ConfirmRequest
) -> dict[str, Any]:
    await assets_on_or_refuse(connection, request.admission)
    row = await _locked_draft(connection, request.admission.user_id, request.draft_id)
    if row is None:
        return {"status": "gone"}  # already saved or dropped: a double tap saves once
    merged = _final(row)
    now = datetime.now(UTC)
    with recorder.step(StepKind.STORE):
        is_update = merged.get("holding_id") is not None
        holding_id = await (
            _updated_holding(connection, merged)
            if is_update
            else insert_holding(connection, merged, now)
        )
        saved = {**merged, "holding_id": holding_id}
        await insert_amount(connection, saved, recorder.request_id, now)
        await connection.execute(
            delete(holding_drafts).where(holding_drafts.c.draft_id == request.draft_id)
        )
    return {"status": "saved", "holding_id": str(holding_id), "is_update": is_update}


async def confirm_holding_draft(
    engine: AsyncEngine, request: ConfirmRequest, caller_key: str
) -> dict[str, Any]:
    recorder = Recorder(request.admission.user_id, None, RequestKind.HOLDING_CONFIRM)
    work = partial(_save, request=request)
    try:
        return await recorded_request(engine, Gate(request.admission, caller_key), recorder, work)
    except ChangeProblemError as problem:
        return {"status": "problem", "reason": problem.reason}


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
