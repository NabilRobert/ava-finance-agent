"""Adding a holding, or a new amount to one, from the web (slice A3): recorded requests.

The web has no message to read, so no draft: its Add form and the drawer's "Jumlah baru"
save straight away. Each is a `holding_confirm` request, like ✅ on a holding draft
(src/ava/holdings/confirm.py): the gates admit it, a repeat of its idempotency key answers
with the first result instead of saving twice (a double click adds one row), and the
amount row keeps the request's id. The draft's checks apply (`check_change`), plus
`check_fits`, since the web names the unit itself; at most 100 open holdings (AS26). A
custom kind (D61) is checked as src/ava/holdings/kind_choice.py says.

Each answers `{"status": "saved", "holding_id"}`; the route reads the holding back.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import partial

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.api.holding_models import HoldingAddedResponse, RecordedAnswer
from ava.holdings.changes import HoldingDraftChange, check_change
from ava.holdings.confirm import (
    ChangeProblemError,
    DatedAmount,
    insert_amount,
    insert_holding,
)
from ava.holdings.draft_types import HoldingDraft
from ava.holdings.drafts import assets_on_or_refuse
from ava.holdings.edits import (
    HoldingRef,
    check_added_today,
    check_day,
    check_fits,
    locked_holding,
    person_day,
)
from ava.holdings.fields import NewAmountFields, NewHoldingFields
from ava.holdings.kind_choice import check_custom_kind
from ava.metadata.vocabulary import HoldingKind, RequestKind, StepKind
from ava.request.gates import Admission
from ava.request.recorded import Gate, recorded_request
from ava.request.recording import Recorder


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
        description=fields.description,
        unit=fields.unit,
        purchase_currency=fields.purchase_currency,
        yearly_rate_bps=fields.yearly_rate_bps,
    )
    check_change(as_draft, {"kind": fields.kind, "side": fields.side})
    check_fits(fields.kind, fields.unit, fields.yearly_rate_bps, home)


async def _with_custom_kind(
    connection: AsyncConnection, user_id: uuid.UUID, fields: NewHoldingFields
) -> NewHoldingFields:
    """One of the person's own kinds (D61) makes the kind `other`, once it is checked."""
    if fields.custom_kind_id is None:
        return fields
    await check_custom_kind(connection, user_id, fields.custom_kind_id, fields.side, fields.unit)
    return fields.model_copy(update={"kind": HoldingKind.OTHER})


async def _add_holding(
    connection: AsyncConnection, recorder: Recorder, request: NewHoldingRequest
) -> RecordedAnswer:
    admission = request.admission
    await assets_on_or_refuse(connection, admission)
    day = await person_day(connection, admission.user_id)
    fields = await _with_custom_kind(connection, admission.user_id, request.fields)
    _check_new(fields, day.home)
    on_day = fields.on_day or day.today
    check_added_today(on_day, day.today)
    as_draft = HoldingDraft(**fields.model_dump())
    merged: HoldingDraft = {**as_draft, "user_id": admission.user_id, "on_day": on_day}
    now = datetime.now(UTC)
    with recorder.step(StepKind.STORE):
        holding_id = await insert_holding(connection, merged, now)
        amount = DatedAmount(holding_id, admission.user_id, on_day, fields.amount_minor)
        await insert_amount(connection, amount, recorder.request_id, now)
    return HoldingAddedResponse(status="saved", holding_id=str(holding_id)).model_dump(mode="json")


async def _add_amount(
    connection: AsyncConnection, recorder: Recorder, request: NewAmountRequest
) -> RecordedAnswer:
    admission = request.admission
    await assets_on_or_refuse(connection, admission)
    day = await person_day(connection, admission.user_id)
    row = await locked_holding(connection, HoldingRef(admission.user_id, request.holding_id))
    if row.closed_on is not None:
        raise ChangeProblemError("holding_closed")
    on_day = request.fields.on_day or day.today
    check_day(on_day, row.added_on, day.today)
    amount = DatedAmount(request.holding_id, admission.user_id, on_day, request.fields.amount_minor)
    with recorder.step(StepKind.STORE):
        await insert_amount(connection, amount, recorder.request_id, datetime.now(UTC))
    added = HoldingAddedResponse(status="saved", holding_id=str(request.holding_id))
    return added.model_dump(mode="json")


async def add_holding(
    engine: AsyncEngine, request: NewHoldingRequest, caller_key: str, *, starts_on: date | None
) -> RecordedAnswer:
    """Raises ChangeProblemError for a value Yosan won't keep; nothing is then recorded."""
    recorder = Recorder(request.admission.user_id, None, RequestKind.HOLDING_CONFIRM)
    work = partial(_add_holding, request=request)
    return await recorded_request(
        engine, Gate(request.admission, caller_key, starts_on), recorder, work
    )


async def add_amount(
    engine: AsyncEngine, request: NewAmountRequest, caller_key: str, *, starts_on: date | None
) -> RecordedAnswer:
    """Raises ChangeProblemError, or NoSuchHoldingError for another person's holding."""
    recorder = Recorder(request.admission.user_id, None, RequestKind.HOLDING_CONFIRM)
    work = partial(_add_amount, request=request)
    return await recorded_request(
        engine, Gate(request.admission, caller_key, starts_on), recorder, work
    )
