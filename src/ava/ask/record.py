"""How an answered question is written down (A7): the grounding check, the final event, and
the request's last row with its steps, grades, spend, kept result and cached answer.

Split from ask/answer.py, which prepares the question and streams the model's words; this is what
happens once the words are in (or a kept answer is sent).
"""

from collections.abc import Sequence
from contextlib import suppress
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal, NotRequired, TypedDict

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.ask.advice import NO_ADVICE_LINES
from ava.ask.answer_cache import CachedAnswer, keep_answer
from ava.ask.graders import Grade, Pulled, answer_is_tied, entry_names, grade_answer
from ava.ask.grounding import check_grounding, ungrounded_warning
from ava.ask.kind_line import whole_kind_text_in
from ava.ask.money_choice import advises_on_money
from ava.ask.provider_alert import ProviderLimitAlert
from ava.content.tables import idempotency_keys
from ava.database.owner_scope import scope_to
from ava.limits.budget import add_spend
from ava.metadata.vocabulary import (
    CODE_FIGURE_ROUTES,
    ErrorType,
    RefusalReason,
    RequestStatus,
    StepKind,
)
from ava.metadata.writer import record_grades
from ava.request.provider_failure import failure_kind
from ava.request.recording import StepFailedError

if TYPE_CHECKING:
    from ava.ask.answer import PreparedAsk

ADVICE_LINE_GAP = "\n\n"  # a blank line between the answer and the no-advice line


class TextEvent(TypedDict):
    """A piece of the answer's text as it streams, or the warning edited in after it."""

    type: Literal["text"]
    text: str


class ErrorEvent(TypedDict):
    """The answer failed: the model timed out or broke, or the stream did. `reason` is there
    only when the provider refused for spend or credit (D115), so the chats and the web say
    so instead of "try again later"."""

    type: Literal["error"]
    request_id: str
    reason: NotRequired[Literal["provider_limit"]]


class DoneEvent(CachedAnswer):
    """The last event of an answer: the whole text, what it cites, and how it was made.
    `is_grounded` is whether it was shown without the warning (graders.py: answer_is_tied)."""

    type: Literal["done"]
    request_id: str
    is_cached: bool  # sent from the answer cache, with no model
    # The question's language ("en", "id" or "ja"), so a repeat adds the warning in it (D122).
    # Missing from repeats of answers given before bug 144.
    language: NotRequired[str]
    # True: the answer is a whole fixed kind text (D156), so the chats and the web show it
    # once, unrated (bug 251). Sent only: a done event with it is never kept or logged.
    # Missing on every other answer, and older pages that don't read it still work.
    is_kind_text: NotRequired[bool]


# One line of the answer's stream (POST /v1/questions).
type AnswerEvent = TextEvent | ErrorEvent | DoneEvent


async def conclude(engine: AsyncEngine, prepared: "PreparedAsk", answer: str) -> list[AnswerEvent]:
    """Checks the citations, the figures and the advice, then writes and returns the final
    event (and any line under the answer). An answer that isn't tied to the entries is warned
    about (D122), and one that advises on an investment or a loan gets the no-advice line
    (D156): either is failed, and so never kept in the cache."""
    kind_text = whole_kind_text_in(answer)
    if kind_text is not None:
        return [await _conclude_kind_text(engine, prepared, kind_text)]
    recorder = prepared.deps.recorder
    events: list[TextEvent] = []
    deps = prepared.deps
    grounding = check_grounding(answer, deps.retrieved_entry_ids | deps.holdings.holding_ids)
    figures = deps.totals_seen | deps.holdings.figures
    pulled = Pulled(deps.entry_amounts, figures, deps.totals_seen, entry_names(deps.pulled_rows))
    # A fixed reply is Yosan's own line, not the model's: its examples ("コーヒー 500円") are
    # no figures, so only its citations are checked, as before (D122). A plain question's
    # answer (D125) states the search's figures, and a holdings answer (D155) the lookup's,
    # so they are checked like the model's.
    is_fixed = prepared.fixed_answer is not None and prepared.routed.route not in CODE_FIGURE_ROUTES
    is_tied = grounding.is_grounded if is_fixed else answer_is_tied(answer, grounding, pulled)
    advice_line = _advice_line(prepared, answer)
    _record_check(prepared, is_tied, advice_line)
    if advice_line:
        events.append({"type": "text", "text": advice_line})
    if not is_tied:
        events.append({"type": "text", "text": ungrounded_warning(deps.language)})
    done: DoneEvent = {
        "type": "done",
        "request_id": str(recorder.request_id),
        # A repeat shows the line too (whatsapp/answers.py: repeated_answer); the warning it
        # adds itself from is_grounded.
        "answer": answer + advice_line,
        "citations": [str(entry_id) for entry_id in grounding.cited],
        "photos": prepared.deps.photo_ids,
        "is_grounded": is_tied,
        "entry_count": deps.entries_covered,
        "is_cached": False,
        "language": deps.language,
    }
    status = RequestStatus.SUCCEEDED if is_tied and not advice_line else RequestStatus.FAILED
    # No copy of the kind line is kept for a repeat: stored, its words would say which line
    # was sent (D156). A repeat simply reads the message again and sends the same line.
    kept = None if prepared.routed.kind_line is not None else done
    await finish_request(engine, prepared, status, kept, grade_answer(answer, grounding, pulled))
    return [*events, done]


async def _conclude_kind_text(
    engine: AsyncEngine, prepared: "PreparedAsk", kind_text: str
) -> DoneEvent:
    """An answer that holds the kind text, the model's or code's: the text alone, once, with
    no warning and nothing kept for a repeat or the cache (D156, bug 251). It cites and
    states nothing, so it is graded as checked against nothing pulled, as a fixed line is."""
    deps = prepared.deps
    grounding = check_grounding(kind_text, set())
    _record_check(prepared, is_tied=True, advice_line="")
    done: DoneEvent = {
        "type": "done",
        "request_id": str(deps.recorder.request_id),
        "answer": kind_text,
        "citations": [],
        "photos": [],
        "is_grounded": True,
        "entry_count": 0,
        "is_cached": False,
        "language": deps.language,
        "is_kind_text": True,
    }
    grades = grade_answer(kind_text, grounding, Pulled({}, set(), set()))
    await finish_request(engine, prepared, RequestStatus.SUCCEEDED, None, grades)
    return done


def _advice_line(prepared: "PreparedAsk", answer: str) -> str:
    """The no-advice line, set apart, under an answer that advises on an investment or a loan
    (D156); "" for any other answer. Yosan's own lines never advise (test_advises_on_money)."""
    if not advises_on_money(answer):
        return ""
    return ADVICE_LINE_GAP + NO_ADVICE_LINES[prepared.deps.language]


def _record_check(prepared: "PreparedAsk", is_tied: bool, advice_line: str) -> None:
    """The grounding check's step, failed as ungrounded, or as advised when it was tied."""
    with suppress(StepFailedError), prepared.deps.recorder.step(StepKind.GROUNDING_CHECK):
        if not is_tied:
            raise StepFailedError(ErrorType.UNGROUNDED)
        if advice_line:
            raise StepFailedError(ErrorType.ADVISED)


async def send_cached(
    engine: AsyncEngine, prepared: "PreparedAsk", cached: CachedAnswer
) -> list[AnswerEvent]:
    """A kept answer, sent whole: no model, no spend, recorded as a cache hit."""
    request_id = str(prepared.deps.recorder.request_id)
    done: DoneEvent = {
        "type": "done",
        "request_id": request_id,
        **cached,
        "is_cached": True,
        "language": prepared.deps.language,
    }
    await finish_request(engine, prepared, RequestStatus.SUCCEEDED, done)
    return [{"type": "text", "text": cached["answer"]}, done]


async def finish_request(
    engine: AsyncEngine,
    prepared: "PreparedAsk",
    # How it ended; a RefusalReason means refused for that reason (D115).
    outcome: RequestStatus | RefusalReason,
    done: DoneEvent | None,  # None: a failed answer, which keeps no result
    grades: Sequence[Grade] = (),
) -> None:
    """The final request row, the steps, the grades, the spend, the result kept for repeats,
    and a new grounded answer kept in the cache."""
    recorder = prepared.deps.recorder
    is_hit = prepared.cached is not None
    is_refusal = isinstance(outcome, RefusalReason)
    status = RequestStatus.REFUSED if is_refusal else outcome
    refusal = outcome if is_refusal else None
    spent = sum(step.estimated_cost_microusd for step in recorder.steps)
    now = datetime.now(UTC)
    async with engine.begin() as connection:
        await scope_to(connection, prepared.deps.owner)  # the cached answer is the owner's
        await recorder.save(connection, recorder.request_record(status, refusal, cache_hit=is_hit))
        await record_grades(connection, [grade.record(recorder.request_id) for grade in grades])
        await add_spend(connection, now, spent)
        if done is None:
            return
        # Two copies of one question can both pass G5 and both answer; the second one's key
        # gives way, so its spend and final row above still commit.
        await connection.execute(
            insert(idempotency_keys)
            .values(
                idempotency_key=prepared.idempotency_key,
                request_id=recorder.request_id,
                response=done,
                created_at=now,
            )
            .on_conflict_do_nothing()
        )
        if status == RequestStatus.SUCCEEDED and not is_hit and prepared.cache_key is not None:
            await keep_answer(connection, prepared.cache_key, done, now)


async def failed_event(
    engine: AsyncEngine,
    prepared: "PreparedAsk",
    failure: StepFailedError,
    alert: ProviderLimitAlert | None,
) -> ErrorEvent:
    """The failed answer's final row and event. Out of credit, it's a refusal with its own
    reply, not counted against the person's questions, and `alert` tells the admin (D115)."""
    request_id = str(prepared.deps.recorder.request_id)
    if failure.provider is None or failure_kind(failure.provider) != "out_of_credit":
        await finish_request(engine, prepared, RequestStatus.FAILED, None)
        return {"type": "error", "request_id": request_id}
    await finish_request(engine, prepared, RefusalReason.PROVIDER_LIMIT, None)
    if alert is not None:
        alert.tell(failure.provider.status_code)  # in the background: the reply doesn't wait
    return {"type": "error", "request_id": request_id, "reason": "provider_limit"}
