"""Answering a question (A5-A7): gates, cache, budget, load, the model, streaming, grounding.

`prepare` runs before any answer is sent: the gates (G1-G5), the answer cache, the
spending cap, load shedding, and the first write of the request row. A cached answer
needs no model, so it skips the cap and the line. `answer_stream` then sends the cached
answer, or waits for a model slot and streams the model's words as they come, checks the
citations once the answer is complete, and edits in a warning if it isn't grounded
(phase 4: streaming versus the grounding check). A grounded answer is kept in the cache.
A question asked in an Ask thread brings the turns Ava remembers of it (D37,
chat_memory.py); with any remembered, the cache is skipped both ways. A question in a
language Yosan doesn't answer in is refused at the gate step (D41, languages.py).

The router reads each question first (D64, ask/router.py). A fixed reply (advice,
secrets, someone else's money, off topic, about Yosan, small talk) is sent with no model:
it skips the cache, the cap and the line; only small talk skips the day's limit (D112). Once
plans apply, a question about the plans gets a fixed line pointing to Paket (D147). A holdings
question gets its rows from code, then one model call with no tools writes the answer
(ask/routes.py). Everything else, follow-ups included, goes to the agent as before.
"""

import asyncio
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, AsyncExitStack, aclosing, nullcontext
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from pydantic_ai import Agent, CancellationToken
from pydantic_ai.models import Model
from pydantic_ai.result import StreamedRunResult
from pydantic_ai.settings import ModelSettings
from pydantic_ai.toolsets import AbstractToolset
from pydantic_ai.usage import RunUsage
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.ask.agent import ANSWER_LIMITS, ROWS_LIMITS, build_ask_agent, build_rows_agent
from ava.ask.answer_cache import AskedIn, CachedAnswer, CacheKey, cache_key, find_answer
from ava.ask.answer_tables import TableFiller
from ava.ask.chat_memory import RememberedTurn, as_message_history
from ava.ask.code_rules import rule_of
from ava.ask.complaint_lines import route_complaint
from ava.ask.deadline import Deadline
from ava.ask.judge import AnswerToJudge, Judging, maybe_judge, question_to_judge
from ava.ask.kind_line import kind_line_for
from ava.ask.load_shedding import LoadShedder, Ticket
from ava.ask.model_retry import with_one_retry
from ava.ask.model_run import RunControls, stop_run
from ava.ask.money_choice import own_category_names
from ava.ask.off_topic import names_an_entry
from ava.ask.plan_counts import count_plan_route
from ava.ask.plan_gate import PlanAsk, admit_model_answer, plans_apply
from ava.ask.provider_alert import ProviderLimitAlert
from ava.ask.quick_questions import asked_as_typed
from ava.ask.record import AnswerEvent, conclude, failed_event, finish_request, send_cached
from ava.ask.router import TO_AGENT, Routed, route_question
from ava.ask.routes import answer_by_code, holdings_rows, rows_prompt
from ava.ask.rule_switches import SwitchCache
from ava.ask.rule_watch import RuleWatch
from ava.ask.tools import AskDeps, ask_toolset
from ava.entries.categoriser import Categoriser
from ava.languages import is_answer_language
from ava.limits.budget import ensure_budget
from ava.limits.rate_limits import PersonLimits
from ava.metadata.vocabulary import (
    UNCOUNTED_ROUTES,
    UNJUDGED_ROUTES,
    RefusalReason,
    RequestKind,
    RequestStatus,
    Route,
    StepKind,
)
from ava.metadata.writer import record_route
from ava.plans.plan_shares import ShareCheck, ensure_shares
from ava.request.gates import Admission, RefusedError, admit, stored_key
from ava.request.owners import owner_of, owner_today, question_language
from ava.request.recorded import refused
from ava.request.recording import ModelUsage, Recorder, StepFailedError, failed_model_step

GENERATE_TIMEOUT_SECONDS = 12.0  # silence from the model; the speed bar is 15 s (N7)
# The whole answer, tool calls included: twice the bar, past which it has failed anyway.
ANSWER_DEADLINE_SECONDS = 30.0


@dataclass(frozen=True)
class AskServices:
    model: Model
    model_name: str  # the price list's name for it
    caller_key: str
    monthly_budget_usd: float
    # In-process by default; through mcp-gateway when AVA_TOOLS_URL is set
    # (src/ava/ask/mcp_tools.py).
    toolset: AbstractToolset[AskDeps] = ask_toolset
    shedder: LoadShedder = field(default_factory=LoadShedder)
    # Guesses categories the word lists can't place (D31); None in tests that don't need it.
    categoriser: "Categoriser | None" = None
    judging: Judging | None = None  # grades a sample of answers (D33); None: no judge
    limits: PersonLimits = field(default_factory=PersonLimits)  # per person (D38, rule 12)
    # Tells the admin when the provider is out of credit (D115); None: no one is told.
    provider_alert: ProviderLimitAlert | None = None
    # The day plans start (D129); None, or a day to come: no plan limit for anyone.
    plans_start_on: date | None = None
    # Whether code answers entries questions by recipe (D155, AVA_QUESTION_RECIPES_ON).
    recipes_on: bool = False
    # Whether a complaint about Yosan is pointed to a report (D158, REPORTS_ON).
    reports_on: bool = False
    # The code rules switched off (D157), read again once a minute; always read, since the
    # operator's switch holds without the watch.
    rule_switches: SwitchCache = field(default_factory=SwitchCache)
    # Switches off a rule with too many bad signs (D157); None: AVA_RULE_WATCH_ON is unset.
    rule_watch: RuleWatch | None = None
    # Built from the model and the toolset, once (src/ava/ask/agent.py).
    agent: Agent[AskDeps, str] = field(init=False, repr=False, compare=False)
    rows_agent: Agent[AskDeps, str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        # Frozen: the one way to set a field derived from the others.
        object.__setattr__(self, "agent", build_ask_agent(self.model, self.toolset))
        object.__setattr__(self, "rows_agent", build_rows_agent(self.model))


# Loads the thread's earlier turns (D37), called once the gates have let the person in.
Recall = Callable[[AsyncConnection], Awaitable[Sequence[RememberedTurn]]]


@dataclass(frozen=True)
class Question:
    admission: Admission
    text: str
    recall: Recall | None = None  # None: a one-shot question, as the offline suite asks


@dataclass(frozen=True)
class PreparedAsk:
    deps: AskDeps
    today: date
    idempotency_key: str
    # None for a follow-up: an answer that leans on earlier turns is never looked up or kept.
    cache_key: CacheKey | None
    # A hit: the kept answer, sent without the model. A miss: a place in line for the model.
    # Neither for a fixed reply, which needs no model.
    cached: CachedAnswer | None
    ticket: Ticket | None
    earlier: Sequence[RememberedTurn] = ()
    # A fixed route's line (D64) or a plain question's answer (D125), sent without the model.
    fixed_answer: str | None = None
    routed: Routed = TO_AGENT


async def prepare(
    engine: AsyncEngine, question: Question, services: AskServices
) -> PreparedAsk | dict[str, object]:
    """Gates, cache, cap, load and the first request row; a dict means refused or repeated:
    the refusal, or the first answer's `done` event, as the gates' plumbing gives it."""
    admission = question.admission
    recorder = Recorder(admission.user_id, admission.business_id, RequestKind.ASK)
    context = "business" if admission.business_id else "personal"
    deps = AskDeps(engine, owner_of(admission), context, recorder)
    try:
        async with engine.begin() as connection:
            with recorder.step(StepKind.GATE):
                repeat = await admit(
                    connection,
                    admission,
                    services.caller_key,
                    RequestKind.ASK,
                    starts_on=services.plans_start_on,
                )
                if repeat is None:
                    await _admit_unless_kind(services, admission.user_id, question.text)
                    _check_language(question.text)
            if repeat is not None:
                return repeat
            prepared = await _look_up_or_line_up(connection, deps, question, services)
            await recorder.save(connection, recorder.request_record(RequestStatus.RUNNING))
            routed = prepared.routed
            await record_route(connection, recorder.request_id, routed.route, rule_of(routed))
    except RefusedError as refusal:
        # The route, once read, stays with the refusal (bug 196): the share counts it as
        # turned away, not as a question with none.
        return await refused(engine, recorder, refusal, deps.route)
    return prepared


async def _admit_unless_kind(services: AskServices, user_id: uuid.UUID, text: str) -> None:
    """The per-minute limit, which no message for the kind line waits on (D156)."""
    if kind_line_for(text) is None:
        await services.limits.admit_question(user_id)


def _check_language(text: str) -> None:
    """D41: English, Indonesian or Japanese; anything else is refused before the cache or model."""
    if not is_answer_language(text):
        raise RefusedError(RefusalReason.UNSUPPORTED_LANGUAGE)


async def _look_up_or_line_up(
    connection: AsyncConnection, deps: AskDeps, question: Question, services: AskServices
) -> PreparedAsk:
    """A cached answer if there is one; otherwise the cap, then a place in the model's line."""
    admission = question.admission
    today = await owner_today(connection, admission.user_id)
    deps.today = today
    earlier = await question.recall(connection) if question.recall else ()
    asked = await asked_as_typed(connection, admission.user_id, question.text, earlier)
    deps.language = await question_language(connection, admission.user_id, asked)
    idempotency_key = stored_key(admission, RequestKind.ASK)
    own_ids = (admission.user_id, admission.business_id)
    own_names = await own_category_names(connection, deps.owner)
    routed = route_question(asked, bool(earlier), own_ids, own_names)
    if routed.route == Route.OFF_TOPIC and routed.kind_line is None:  # D156: their own entry?
        routed = TO_AGENT if await names_an_entry(connection, deps.owner, asked) else routed
    deps.rules_off = await services.rule_switches.rules_off(deps.engine)
    routed = route_complaint(
        question.text, routed, is_reports_on=services.reports_on, rules_off=deps.rules_off
    )
    deps.route = routed.route
    plan_ask = await _meet_daily_rule(connection, deps.recorder, (routed, today), services)
    plans_on = plan_ask is not None
    deps.recipes_on = services.recipes_on
    fixed, routed = await answer_by_code(deps, asked, earlier, routed, plans_on)
    deps.route = routed.route  # a plan or plain answer took another route than the router's
    if plans_on:
        await count_plan_route(connection, asked, routed.route)
    if fixed is not None:
        return PreparedAsk(deps, today, idempotency_key, None, None, None, earlier, fixed, routed)
    key, cached = None, None
    if not earlier:
        with deps.recorder.step(StepKind.CACHE_LOOKUP):
            asked_in = AskedIn(deps.context, deps.language)
            key = await cache_key(connection, deps.owner, asked_in, today, question.text)
            cached = await find_answer(connection, key, datetime.now(UTC))
    ticket = None if cached else await _admit_to_model(connection, deps, services, plan_ask)
    return PreparedAsk(deps, today, idempotency_key, key, cached, ticket, earlier, None, routed)


async def _meet_daily_rule(
    connection: AsyncConnection,
    recorder: Recorder,
    asked: tuple[Routed, date],
    services: AskServices,
) -> PlanAsk | None:
    """The old 30 a day, or, once plans apply, the question as the plans see it (D129):
    then only a model's answer counts, at the model's door. `asked`: the question's route
    and the asker's own day."""
    routed, today = asked
    plan_ask = PlanAsk(
        recorder.request_id,
        recorder.user_id,
        recorder.business_id,
        today,
        services.plans_start_on,
    )
    if await plans_apply(connection, plan_ask):
        return plan_ask
    # Small talk costs nothing, so it is answered past the day's limit and isn't counted
    # (D112); nor is a complaint about Yosan (D158). Every other question counts, fixed
    # refusals too: they are still judged.
    if routed.route not in UNCOUNTED_ROUTES and routed.kind_line is None:  # D156
        now = datetime.now(UTC)
        await services.limits.admit_daily_question(connection, recorder.user_id, now)
    return None


async def _admit_to_model(
    connection: AsyncConnection, deps: AskDeps, services: AskServices, plan_ask: PlanAsk | None
) -> Ticket:
    """The plan's check (when plans apply), the budget's, then a place in the model's line."""
    plan = None if plan_ask is None else await admit_model_answer(connection, plan_ask)
    now, budget_usd = datetime.now(UTC), services.monthly_budget_usd
    await ensure_budget(connection, budget_usd, now)
    starts_on = None if plan_ask is None else plan_ask.starts_on
    check = ShareCheck(deps.recorder.user_id, budget_usd, now, starts_on)
    await ensure_shares(connection, check, plan)
    return services.shedder.admit()


async def _generate(
    prepared: PreparedAsk, services: AskServices, text: str, answer: list[str]
) -> AsyncGenerator[str]:
    """Streams the answer's words, tried once more after a transient provider error (D115),
    within one deadline for both."""
    deadline = Deadline(ANSWER_DEADLINE_SECONDS)

    def attempt(number: int) -> AsyncGenerator[str]:
        return _generate_once(prepared, services, text, _Try(answer, deadline, number))

    async with aclosing(with_one_retry(attempt, answer, deadline)) as words:
        async for delta in words:
            yield delta


@dataclass(frozen=True)
class _Try:
    """One try at the answer: where its words go, the deadline both tries share, and its
    number, recorded as the generate step's attempt."""

    answer: list[str]
    deadline: Deadline
    number: int


async def _generate_once(
    prepared: PreparedAsk, services: AskServices, text: str, attempt: _Try
) -> AsyncGenerator[str]:
    """One try at the answer's words; a timeout or model error becomes a failed step."""
    answer, deadline = attempt.answer, attempt.deadline
    with prepared.deps.recorder.step(StepKind.GENERATE, attempt.number) as usage:
        if prepared.fixed_answer is not None:
            answer.append(prepared.fixed_answer)
            yield prepared.fixed_answer
            return
        # PydanticAI adds to this one object as it calls the model, so what a failed run
        # paid for is still known, even when it fails while opening (tool calls).
        spent = RunUsage()
        cancel = CancellationToken()
        try:
            controls = RunControls(deadline, spent, cancel)
            opener = asyncio.current_task()
            async with AsyncExitStack() as stack:
                streaming = await _open_stream(prepared, services, text, controls)
                # Tool calls happen while the stream opens, so the opening is bounded too.
                run = await deadline.wait(stack.enter_async_context(streaming))
                # The model writes [[entries]]; Yosan fills in the rows (answer_tables.py).
                deps = prepared.deps
                filler = TableFiller(deps.pulled_rows, deps.language, deps.today)
                deltas = deadline.each(run.stream_text(delta=True))
                try:
                    async for delta in deltas:
                        if shown := filler.feed(delta):
                            answer.append(shown)
                            yield shown
                except GeneratorExit:
                    await stop_run(cancel, deltas, stack, opener)
                    raise
                if rest := filler.finish():
                    answer.append(rest)
                    yield rest
        except StepFailedError:
            raise
        except Exception as error:
            raise failed_model_step(error) from error
        finally:
            # Counted even when the answer fails: the calls made were paid for, and the
            # spending cap (N1) must see them.
            usage.append(ModelUsage(services.model_name, spent.input_tokens, spent.output_tokens))


async def _open_stream(
    prepared: PreparedAsk, services: AskServices, text: str, controls: RunControls
) -> AbstractAsyncContextManager[StreamedRunResult[AskDeps, str]]:
    """The agent's run, or for a holdings route code can answer, the rows agent's single
    call with the rows looked up first (D64)."""
    rows = await controls.deadline.wait(holdings_rows(prepared.deps, prepared.routed))
    agent, limits, prompt = services.agent, ANSWER_LIMITS, text
    if rows is not None:
        agent, limits, prompt = services.rows_agent, ROWS_LIMITS, rows_prompt(text, rows)
    return agent.run_stream(
        prompt,
        message_history=as_message_history(prepared.earlier),
        deps=prepared.deps,
        model_settings=ModelSettings(timeout=GENERATE_TIMEOUT_SECONDS),
        usage_limits=limits,
        usage=controls.spent,
        cancellation_token=controls.cancel,
    )


async def answer_stream(
    engine: AsyncEngine, prepared: PreparedAsk, services: AskServices, text: str
) -> AsyncGenerator[AnswerEvent]:
    """The kept answer, or the model's words as they come once a model slot is free."""
    if prepared.cached is not None:
        for event in await send_cached(engine, prepared, prepared.cached):
            yield event
        return
    closing = _Closing()
    try:
        async with _model_turn(prepared):
            # Each generator closes the one inside it, in this task (bug 82, model_run.py).
            events = _answer_in_turn(engine, prepared, services, text, closing)
            async with aclosing(events):
                async for event in events:
                    yield event
    except (asyncio.CancelledError, GeneratorExit):
        # The caller went away, while waiting for a model slot or mid-answer: close the
        # request as failed, never leave it running. Cancelled while waiting on the model,
        # the generate step is recorded as cancelled; closed between two words, the run is
        # cancelled and closed in this task first (model_run.py: stop_run).
        if not closing.is_done:
            await asyncio.shield(finish_request(engine, prepared, RequestStatus.FAILED, None))
        raise


def _model_turn(prepared: PreparedAsk) -> AbstractAsyncContextManager[object]:
    """A model slot for the answer; a fixed reply uses no model, so it waits for none."""
    if prepared.fixed_answer is not None:
        return nullcontext()
    assert prepared.ticket is not None  # every question that missed the cache was admitted
    return prepared.ticket.turn()


@dataclass
class _Closing:
    """Whether the request's final row is written, so a caller leaving late doesn't write
    it twice."""

    is_done: bool = False


async def _answer_in_turn(
    engine: AsyncEngine,
    prepared: PreparedAsk,
    services: AskServices,
    text: str,
    closing: _Closing,
) -> AsyncGenerator[AnswerEvent]:
    answer: list[str] = []
    try:
        async with aclosing(_generate(prepared, services, text, answer)) as words:
            async for delta in words:
                yield {"type": "text", "text": delta}
    except StepFailedError as failure:
        closing.is_done = True
        yield await failed_event(engine, prepared, failure, services.provider_alert)
        return
    whole = "".join(answer)
    concluded = await conclude(engine, prepared, whole)
    closing.is_done = True
    if services.rule_watch is not None:  # after the answer is kept: its grades are counted
        services.rule_watch.review_soon(engine, rule_of(prepared.routed))
    for event in concluded:
        yield event
    if prepared.routed.route in UNJUDGED_ROUTES or prepared.routed.kind_line is not None:
        # Small talk answers nothing (D112), a plain answer has no model to check (D125), and
        # the kind line's message is never sent to a model (D156).
        return
    entries = [*prepared.deps.pulled_rows, *prepared.deps.holdings.lines]
    question = question_to_judge(prepared.earlier, text, prepared.fixed_answer is not None)
    judged = AnswerToJudge(prepared.deps.recorder, question, entries, whole)
    maybe_judge(engine, services.judging, judged)
