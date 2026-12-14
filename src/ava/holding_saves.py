"""Adding a holding, or a new amount to one, from the web (slice A3): recorded requests.

The web has no message to read, so no draft: its Add form and the drawer's "Jumlah baru"
save straight away. Each is a `holding_confirm` request, like ✅ on a holding draft
(src/ava/holding_confirm.py): the gates admit it, a repeat of its idempotency key answers
with the first result instead of saving twice (a double click adds one row), and the
amount row keeps the request's id. The draft's checks apply (`check_change`), plus
`check_fits`, since the web names the unit itself; at most 100 open holdings (AS26).

Each answers `{"status": "saved", "holding_id"}`; the route reads the holding back.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from typing import Any

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.asset_units import CURRENCY_DIGITS
from ava.gates import Admission
from ava.holding_confirm import (
    ChangeProblemError,
    HoldingDraftChange,
    check_change,
    insert_amount,
    insert_holding,
)
from ava.holding_drafts import assets_on_or_refuse
from ava.holding_edits import (
    HoldingRef,
    check_added_today,
    check_day,
    check_fits,
    locked_holding,
    person_day,
)
from ava.holding_fields import NewAmountFields, NewHoldingFields
from ava.metadata.vocabulary import RequestKind, StepKind
from ava.recorded import Gate, recorded_request
from ava.recording import Recorder


@dataclass(frozen=True)
class NewHoldingRequest:
    admission: Admission
    fields: NewHoldingFields


@dataclass(frozen=True)
class NewAmountRequest:
    admission: Admission
    holding_id: uuid.UUID
    fields: NewAmountFields


def _check_new(fields: NewHoldingFields, home: str) -> None:
    as_draft = HoldingDraftChange(
        kind=fields.kind,
        name=fields.name,
        unit=fields.unit,
        purchase_currency=fields.purchase_currency,
        yearly_rate_bps=fields.yearly_rate_bps,
    )
    check_change(as_draft, {"kind": fields.kind})
    # check_change lets a purchase currency equal to the unit through, even XAU (reported
    # with tests/test_holdings_api.py::test_a_metal_is_refused_as_a_purchase_currency).
    if fields.purchase_currency is not None and fields.purchase_currency not in CURRENCY_DIGITS:
        raise ChangeProblemError("unknown_unit")
    check_fits(fields.kind, fields.unit, fields.yearly_rate_bps, home)


async def _add_holding(
    connection: AsyncConnection, recorder: Recorder, request: NewHoldingRequest
) -> dict[str, Any]:
    admission = request.admission
    await assets_on_or_refuse(connection, admission)
    day = await person_day(connection, admission.user_id)
    _check_new(request.fields, day.home)
    on_day = request.fields.on_day or day.today
    check_added_today(on_day, day.today)
    merged = {**request.fields.model_dump(), "user_id": admission.user_id, "on_day": on_day}
    now = datetime.now(UTC)
    with recorder.step(StepKind.STORE):
        holding_id = await insert_holding(connection, merged, now)
        saved = {**merged, "holding_id": holding_id}
        await insert_amount(connection, saved, recorder.request_id, now)
    return {"status": "saved", "holding_id": str(holding_id)}


async def _add_amount(
    connection: AsyncConnection, recorder: Recorder, request: NewAmountRequest
) -> dict[str, Any]:
    admission = request.admission
    await assets_on_or_refuse(connection, admission)
    day = await person_day(connection, admission.user_id)
    row = await locked_holding(connection, HoldingRef(admission.user_id, request.holding_id))
    if row["closed_on"] is not None:
        raise ChangeProblemError("holding_closed")
    on_day = request.fields.on_day or day.today
    check_day(on_day, row["added_on"], day.today)
    amount = {
        "holding_id": request.holding_id,
        "user_id": admission.user_id,
        "on_day": on_day,
        "amount_minor": request.fields.amount_minor,
    }
    with recorder.step(StepKind.STORE):
        await insert_amount(connection, amount, recorder.request_id, datetime.now(UTC))
    return {"status": "saved", "holding_id": str(request.holding_id)}


async def add_holding(
    engine: AsyncEngine, request: NewHoldingRequest, caller_key: str
) -> dict[str, Any]:
    """Raises ChangeProblemError for a value Yosan won't keep; nothing is then recorded."""
    recorder = Recorder(request.admission.user_id, None, RequestKind.HOLDING_CONFIRM)
    work = partial(_add_holding, request=request)
    return await recorded_request(engine, Gate(request.admission, caller_key), recorder, work)


async def add_amount(
    engine: AsyncEngine, request: NewAmountRequest, caller_key: str
) -> dict[str, Any]:
    """Raises ChangeProblemError, or NoSuchHoldingError for another person's holding."""
    recorder = Recorder(request.admission.user_id, None, RequestKind.HOLDING_CONFIRM)
    work = partial(_add_amount, request=request)
    return await recorded_request(engine, Gate(request.admission, caller_key), recorder, work)
