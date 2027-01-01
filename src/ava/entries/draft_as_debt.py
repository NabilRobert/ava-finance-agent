"""A draft read as a payment that is really a new debt (D162): "cicilan motor 1,2jt" can also be
money just borrowed. The spending's draft goes, and a draft of the debt takes its place.

Nothing is saved here: the debt waits for its own confirm (holdings/confirm.py), where its name
and amount can still change. Both happen in one transaction, so neither draft is lost or doubled.
"""

import uuid
from datetime import date
from functools import partial

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.api.holding_models import HoldingDraftReadResponse, RecordedAnswer
from ava.ask.chat import mark_draft
from ava.content.chat_tables import DraftOutcome
from ava.entries.confirm import discard_draft
from ava.entries.draft_changes import locked_draft
from ava.entries.draft_row import with_changes
from ava.holdings.drafts import assets_on_or_refuse, store_holding_draft
from ava.metadata.vocabulary import HoldingKind, HoldingSide, RequestKind
from ava.request.gates import Admission
from ava.request.owners import owner_now
from ava.request.recorded import Gate, recorded_request
from ava.request.recording import Recorder


async def _swap(
    connection: AsyncConnection, recorder: Recorder, admission: Admission, draft_id: uuid.UUID
) -> RecordedAnswer:
    await assets_on_or_refuse(connection, admission)
    draft = with_changes(await locked_draft(connection, admission, draft_id))
    await discard_draft(connection, admission, draft_id)
    await mark_draft(connection, admission.user_id, draft_id, DraftOutcome.DISCARDED)
    shown = await store_holding_draft(
        connection,
        recorder,
        {
            "draft_id": uuid.uuid4(),
            "user_id": admission.user_id,
            "holding_id": None,  # always a new debt, even beside a loan of the same name
            "side": HoldingSide.OWED,
            "kind": HoldingKind.LOAN,
            "name": draft.transaction_name,
            "unit": draft.currency,
            "amount_minor": draft.amount_minor,  # None: the debt's card asks for it
            "amount_choices": None,
            # The payment's day says nothing of the debt's: its confirm saves that day (AS13).
            "on_day": (await owner_now(connection, admission.user_id)).date(),
        },
    )
    answer = HoldingDraftReadResponse(**shown.model_dump(), which_holding=[])
    return answer.model_dump(mode="json")


async def draft_as_debt(
    engine: AsyncEngine,
    admission: Admission,
    draft_id: uuid.UUID,
    caller_key: str,
    *,
    starts_on: date | None,
) -> RecordedAnswer:
    """The debt's draft. Raises DraftChangeError when the spending's draft is gone."""
    recorder = Recorder(admission.user_id, None, RequestKind.HOLDING_DRAFT)
    work = partial(_swap, admission=admission, draft_id=draft_id)
    return await recorded_request(engine, Gate(admission, caller_key, starts_on), recorder, work)
