"""Settings: Arthur's shorter .env names work, and the base URL gets its /v1."""

import pytest

from ava.settings import AvaSettings


def _settings(monkeypatch: pytest.MonkeyPatch, **environment: str) -> AvaSettings:
    for name in ("AVA_MODEL_BASE_URL", "SUMOPOD_BASE_URL", "AVA_ANSWER_MODEL", "AI_MODEL"):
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
    settings = _settings(monkeypatch, AVA_ANSWER_MODEL="gpt-5-mini", AI_MODEL="qwen3.5:4b")
    assert settings.answer_model == "gpt-5-mini"


def test_reasoning_can_be_turned_off_for_a_local_model(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, AVA_ANSWER_REASONING_EFFORT="none")
    assert settings.answer_reasoning_effort == "none"
