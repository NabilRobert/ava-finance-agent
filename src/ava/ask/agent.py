"""The answer model's Agent, built once per AskServices and reused for every question.

PydanticAI's agents are made once: the model and the tools are fixed for a run of Yosan.
What changes per question, personal or business, the person's today and the question's
language, comes in AskDeps
and is read by the instructions function, so the model is sent exactly the text it was
sent when an Agent was built per question (tests/ava/ask/test_model_prompts.py pins it).

ANSWER_LIMITS caps one answer's model requests and tool calls, so a model that keeps
calling tools is stopped within a few calls, not by the 30 s deadline after many paid
ones, and its input tokens, so an oversized conversation is stopped after the request that
showed it. Past a limit PydanticAI raises UsageLimitExceeded, which ask/answer.py records as a
failed GENERATE step (model_error), like any other model failure.

The rows agent (D64) answers a holdings question the router took: code has already
fetched the rows, so it has no tools and makes one request (ROWS_LIMITS).
"""

from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model
from pydantic_ai.toolsets import AbstractToolset
from pydantic_ai.usage import UsageLimits

from ava.ask.prompts import instructions_for, rows_instructions_for
from ava.ask.tools import AskDeps
from ava.telemetry import MODEL_SPANS_WITHOUT_CONTENT

# How many tools good answers call: 0 to 2 in the 50 saved benchmark runs on the real model
# (43 called one; data/benchmark/failed_runs.json), at most 3 in the synthetic week. Twice
# the most seen, so a good answer never meets it.
MAX_TOOL_CALLS = 6
# A request per round of tool calls, plus the answer: three rounds and the answer are four.
MAX_MODEL_REQUESTS = 6
# Input tokens one answer may send, summed over its requests (each resends the conversation
# so far). One request: the instructions and tool definitions (about 2,500 tokens), D37's
# memory (4,000) and a long question (about 1,000), so about 7,500. A full find_my_entries
# page (MAX_ENTRY_ROWS rows) adds about 3,000. The longest good answer, three tool rounds of
# a full page each and then the answer, is four requests: 4 x 7,500 + (1 + 2 + 3) x 3,000 =
# 48,000, rounded up. A conversation bigger than memory allows (bug hunt 117 saw 240,000
# characters in one request) is stopped after its first request, not paid for six times.
MAX_INPUT_TOKENS = 50_000
ANSWER_LIMITS = UsageLimits(
    request_limit=MAX_MODEL_REQUESTS,
    tool_calls_limit=MAX_TOOL_CALLS,
    input_tokens_limit=MAX_INPUT_TOKENS,
)
ROWS_LIMITS = UsageLimits(request_limit=1, tool_calls_limit=0)  # one call, no tool round


def build_ask_agent(model: Model, toolset: AbstractToolset[AskDeps]) -> Agent[AskDeps, str]:
    agent = Agent(
        model,
        deps_type=AskDeps,
        toolsets=[toolset],
        capabilities=[MODEL_SPANS_WITHOUT_CONTENT],
    )

    @agent.instructions
    def for_this_question(context: RunContext[AskDeps]) -> str:  # pyright: ignore[reportUnusedFunction]
        deps = context.deps
        return instructions_for(deps.context, deps.today, deps.language)

    return agent


def build_rows_agent(model: Model) -> Agent[AskDeps, str]:
    agent = Agent(model, deps_type=AskDeps, capabilities=[MODEL_SPANS_WITHOUT_CONTENT])

    @agent.instructions
    def for_these_rows(context: RunContext[AskDeps]) -> str:  # pyright: ignore[reportUnusedFunction]
        deps = context.deps
        return rows_instructions_for(deps.context, deps.today, deps.language)

    return agent
