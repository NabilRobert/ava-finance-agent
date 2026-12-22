"""Settings: Arthur's shorter .env names work, and the base URL gets its /v1."""

import pytest
from pydantic_ai.models.openai import OpenAIChatModel

from ava.ask.help_index import OpenAICompatibleEmbedder
from ava.ask.models import build_ask_services
from ava.settings import AvaSettings


def _settings(monkeypatch: pytest.MonkeyPatch, **environment: str) -> AvaSettings:
    for name in (
        "AVA_MODEL_BASE_URL",
        "SUMOPOD_BASE_URL",
        "AVA_ANSWER_MODEL",
        "AI_MODEL",
        "AVA_EMBEDDING_BASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    return AvaSettings(_env_file=None)  # pyright: ignore[reportCallIssue]


def test_a_base_url_without_a_path_gets_the_api_path(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, SUMOPOD_BASE_URL="https://ai.sumopod.com/")
    assert settings.model_base_url == "https://ai.sumopod.com/v1"


def test_a_base_url_with_a_path_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, AVA_MODEL_BASE_URL="http://127.0.0.1:11434/v1")
    assert settings.model_base_url == "http://127.0.0.1:11434/v1"


def test_ai_model_names_the_answer_model(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _settings(monkeypatch, AI_MODEL="qwen3.5:4b").answer_model == "qwen3.5:4b"


def test_the_ava_name_wins_over_the_short_one(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, AVA_ANSWER_MODEL="gpt-5.4-mini", AI_MODEL="qwen3.5:4b")
    assert settings.answer_model == "gpt-5.4-mini"


def test_reasoning_can_be_turned_off_for_a_local_model(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, AVA_ANSWER_REASONING_EFFORT="none")
    assert settings.answer_reasoning_effort == "none"


def test_embeddings_come_from_the_answer_endpoint_unless_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(monkeypatch, AVA_MODEL_BASE_URL="http://127.0.0.1:11434/v1")
    assert settings.embedding_url() == "http://127.0.0.1:11434/v1"


def test_embeddings_can_come_from_another_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(
        monkeypatch,
        AVA_MODEL_BASE_URL="http://127.0.0.1:11434/v1",
        AVA_EMBEDDING_BASE_URL="https://ai.sumopod.com",
    )
    assert settings.model_base_url == "http://127.0.0.1:11434/v1"
    assert settings.embedding_url() == "https://ai.sumopod.com/v1"


def test_only_the_embedder_uses_the_embedding_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(
        monkeypatch,
        AVA_MODEL_BASE_URL="http://127.0.0.1:11434/v1",
        AVA_EMBEDDING_BASE_URL="https://ai.sumopod.com/v1",
        AVA_ANSWER_MODEL="qwen3.5:4b",
    )
    services = build_ask_services(settings, "caller")
    embedder = services.embedder
    model = services.model
    assert isinstance(embedder, OpenAICompatibleEmbedder) and isinstance(model, OpenAIChatModel)
    assert str(embedder._client.base_url) == "https://ai.sumopod.com/v1/"  # pyright: ignore[reportPrivateUsage]
    assert str(model.client.base_url) == "http://127.0.0.1:11434/v1/"
