"""The answer model's Agent, built once per AskServices and reused for every question.

PydanticAI's agents are made once: the model and the tools are fixed for a run of Yosan.
What changes per question, personal or business and the person's today, comes in AskDeps
and is read by the instructions function, so the model is sent exactly the text it was
sent when an Agent was built per question (tests/test_model_prompts.py pins it).
"""

from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model
from pydantic_ai.toolsets import AbstractToolset

from ava.ask_prompts import RULES, SYSTEM_PROMPTS
from ava.ask_tools import AskDeps
from ava.telemetry import MODEL_SPANS_WITHOUT_CONTENT


def build_ask_agent(model: Model, toolset: AbstractToolset[AskDeps]) -> Agent[AskDeps, str]:
    agent = Agent(
        model,
        deps_type=AskDeps,
        toolsets=[toolset],
        capabilities=[MODEL_SPANS_WITHOUT_CONTENT],
    )

    @agent.instructions
    def for_this_question(context: RunContext[AskDeps]) -> str:  # pyright: ignore[reportUnusedFunction]
        return f"{SYSTEM_PROMPTS[context.deps.context]} {RULES.format(today=context.deps.today)}"

    return agent
