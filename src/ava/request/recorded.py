"""One request's gates, work and record in a single transaction, and the record of a refusal.

Drafting, the form and confirming all run the same way: the gates admit the request (or
answer a repeat from its idempotency key), the work runs, and the response is remembered
under the key and recorded, all committed together. A refusal rolls that transaction
back, so `refused` records it in a transaction of its own; asking and attaching use it too.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.entries.files import FileRefusedError
from ava.metadata.vocabulary import RequestStatus, Route, StepKind
from ava.metadata.writer import record_route
from ava.request.gates import Admission, RefusedError, admit, first_result, remember_result
from ava.request.json_types import JsonBody, JsonObject, json_fields
from ava.request.recording import Recorder

# The part that differs between requests: it gets the open transaction and the recorder,
# and returns the result's own fields (a dict, a TypedDict or a response model).
type Work = Callable[[AsyncConnection, Recorder], Awaitable[JsonBody]]


@dataclass(frozen=True)
class Gate:
    admission: Admission
    caller_key: str
    starts_on: date | None  # the plans' start, for the freeze for not paying (D160)


async def recorded_request(
    engine: AsyncEngine, gate: Gate, recorder: Recorder, work: Work
) -> JsonObject:
    admission = gate.admission
    try:
        async with engine.begin() as connection:
            with recorder.step(StepKind.GATE):
                repeat = await admit(
                    connection, admission, gate.caller_key, recorder.kind, starts_on=gate.starts_on
                )
            if repeat is not None:
                return repeat
            response: JsonObject = {
                "request_id": str(recorder.request_id),
                **json_fields(await work(connection, recorder)),
            }
            await remember_result(
                connection, admission, recorder.kind, recorder.request_id, response
            )
            await recorder.save(connection, recorder.request_record(RequestStatus.SUCCEEDED))
        return response
    except RefusedError as refusal:
        return await refused(engine, recorder, refusal)
    except IntegrityError:
        # Usually the same request arriving twice at once: both passed G5, the other one
        # kept its result first, so answer with that. Any other clash has no first result.
        first = await first_result(engine, admission, recorder.kind)
        if first is None:
            raise
        return first


async def failed(engine: AsyncEngine, recorder: Recorder, detail: str) -> JsonObject:
    """A request that broke on Ava's side, recorded with its failed step; `detail` says what
    to do."""
    async with engine.begin() as connection:
        await recorder.save(connection, recorder.request_record(RequestStatus.FAILED))
    return {"request_id": str(recorder.request_id), "status": "failed", "detail": detail}


async def refused(
    engine: AsyncEngine,
    recorder: Recorder,
    refusal: RefusedError | FileRefusedError,
    route: Route | None = None,
) -> JsonObject:
    """Records the refusal, with the question's route when the router had read it (None:
    it hadn't, or this is no question)."""
    async with engine.begin() as connection:
        await recorder.save(
            connection, recorder.request_record(RequestStatus.REFUSED, refusal.reason)
        )
        if route is not None:
            await record_route(connection, recorder.request_id, route)
    response: JsonObject = {
        "request_id": str(recorder.request_id),
        "status": "refused",
        "reason": refusal.reason.value,
    }
    back_on = refusal.back_on if isinstance(refusal, RefusedError) else None
    if back_on is not None:
        response["back_on"] = back_on.isoformat()
    if isinstance(refusal, RefusedError):
        response.update(refusal.unpaid_fields())  # frozen for not paying (D160)
    return response
