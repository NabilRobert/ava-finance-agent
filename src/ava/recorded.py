"""One request's gates, work and record in a single transaction, and the record of a refusal.

Drafting, the form and confirming all run the same way: the gates admit the request (or
answer a repeat from its idempotency key), the work runs, and the response is remembered
under the key and recorded, all committed together. A refusal rolls that transaction
back, so `refused` records it in a transaction of its own; asking and attaching use it too.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.files import FileRefusedError
from ava.gates import Admission, RefusedError, admit, remember_result
from ava.metadata.vocabulary import RequestStatus, StepKind
from ava.rate_limits import PersonLimits
from ava.recording import Recorder

# The part that differs between requests: it gets the open transaction and the recorder.
Work = Callable[[AsyncConnection, Recorder], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class Gate:
    admission: Admission
    caller_key: str
    limits: PersonLimits | None = None  # the person's entry limit, for requests that add one


async def recorded_request(
    engine: AsyncEngine, gate: Gate, recorder: Recorder, work: Work
) -> dict[str, Any]:
    admission = gate.admission
    try:
        async with engine.begin() as connection:
            with recorder.step(StepKind.GATE):
                repeat = await admit(connection, admission, gate.caller_key)
                if repeat is None and gate.limits is not None:
                    await gate.limits.admit_entry(admission.user_id)
            if repeat is not None:
                return repeat
            response = {
                "request_id": str(recorder.request_id),
                **await work(connection, recorder),
            }
            assert admission.idempotency_key is not None  # checked by G1
            await remember_result(
                connection, admission.idempotency_key, recorder.request_id, response
            )
            await recorder.save(connection, recorder.request_record(RequestStatus.SUCCEEDED))
        return response
    except RefusedError as refusal:
        return await refused(engine, recorder, refusal)


async def refused(
    engine: AsyncEngine, recorder: Recorder, refusal: RefusedError | FileRefusedError
) -> dict[str, Any]:
    async with engine.begin() as connection:
        await recorder.save(
            connection, recorder.request_record(RequestStatus.REFUSED, refusal.reason)
        )
    return {
        "request_id": str(recorder.request_id),
        "status": "refused",
        "reason": refusal.reason.value,
    }
