"""Builds the answer model from settings (D15).

It talks to an OpenAI-compatible endpoint: SumoPod for gpt-5.4-mini, or
Ollama locally for the benchmark's comparison. A model missing from the price
list is refused at start-up, so the spending cap can never undercount.
"""

from openai import AsyncOpenAI
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
from pydantic_ai.providers.openai import OpenAIProvider

from ava.ask.answer import AskServices
from ava.ask.judge import Judging, ModelJudge
from ava.ask.load_shedding import LoadSettings, LoadShedder
from ava.ask.mcp_tools import gateway_toolset
from ava.ask.provider_alert import ProviderLimitAlert
from ava.ask.rule_watch import RuleWatch
from ava.ask.tools import ask_toolset
from ava.entries.categoriser import ModelCategoriser
from ava.limits.pricing import MICROUSD_PER_INPUT_TOKEN
from ava.limits.rate_limits import LimitSettings, PersonLimits
from ava.settings import AvaSettings
from pipeline.alerts import alerts_from
from pipeline.settings import Settings as PipelineSettings

NO_KEY = "not-needed"  # Ollama ignores the key; the client still wants one
# The OpenAI client retries twice by default, which turned the 12 s limit into
# about 40 s in the real runs. Retries are Ava's own decision (slice 4).
MODEL_CLIENT_RETRIES = 0


def _model_settings(settings: AvaSettings) -> OpenAIChatModelSettings:
    if settings.answer_reasoning_effort is None:
        return OpenAIChatModelSettings()
    return OpenAIChatModelSettings(openai_reasoning_effort=settings.answer_reasoning_effort)


def build_ask_services(settings: AvaSettings, caller_key: str) -> AskServices:
    if settings.answer_model not in MICROUSD_PER_INPUT_TOKEN:
        raise ValueError(
            f"{settings.answer_model} has no price in src/ava/limits/pricing.py: add it first"
        )
    api_key = settings.model_api_key or NO_KEY
    client = AsyncOpenAI(
        base_url=settings.model_base_url, api_key=api_key, max_retries=MODEL_CLIENT_RETRIES
    )
    provider = OpenAIProvider(openai_client=client)
    model = OpenAIChatModel(
        settings.answer_model, provider=provider, settings=_model_settings(settings)
    )
    return AskServices(
        model=model,
        categoriser=ModelCategoriser(model, settings.answer_model),
        judging=Judging(
            ModelJudge(model, settings.answer_model),
            settings.monthly_budget_usd,
            settings.judge_sample_rate,
        ),
        model_name=settings.answer_model,
        caller_key=caller_key,
        monthly_budget_usd=settings.monthly_budget_usd,
        toolset=(
            gateway_toolset(settings.tools_url, settings.gateway_key, settings.token_secret())
            if settings.tools_url
            else ask_toolset
        ),
        shedder=LoadShedder(slots=LoadSettings().model_slots),
        limits=_person_limits(LimitSettings()),
        provider_alert=ProviderLimitAlert(alerts_from(PipelineSettings())),
        plans_start_on=settings.plans_start_on,
        recipes_on=settings.question_recipes_on,
        reports_on=settings.reports_on,
        rule_watch=RuleWatch(alerts_from(PipelineSettings())) if settings.rule_watch_on else None,
    )


def _person_limits(limits: LimitSettings) -> PersonLimits:
    return PersonLimits(
        questions=limits.questions_per_window, questions_per_day=limits.questions_per_day
    )
