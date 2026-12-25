"""Keeps the tests away from a checkout's own .env (bug 123), used by tests/conftest.py.

Two ways it got in:
- Yosan's settings classes name env_file=".env", so a test building one read the
  checkout's .env for every field the test left out.
- Inspect (init_dotenv, on each eval) and dbt (on import and on each run) call
  load_dotenv(find_dotenv(usecwd=True)), which copies a .env into os.environ for the rest
  of the run, so a later test saw a real-looking admin id.

CI has no .env, so only a developer's machine was hit, with its real keys.

A chdir away from the checkout does not stop the second one everywhere: dagster-dbt changes
into transform/ inside the checkout (dagster_dbt/core/resource.py, pushd(project_dir)) and
imports dbt there for the first time, so dbt's find_dotenv walks up to the checkout's .env.
So load_dotenv itself loads nothing in the tests (stop_loading_dotenv).
"""

import os
from collections.abc import Mapping
from typing import Final

import dotenv
import dotenv.main
from pydantic_settings import BaseSettings

from ava.ask.load_shedding import LoadSettings
from ava.limits.rate_limits import LimitSettings
from ava.settings import AvaSettings
from bot.settings import BotSettings
from pipeline.bigquery.settings import BigQuerySettings
from pipeline.classifier.model import ClassifierSettings
from pipeline.settings import Settings
from web.settings import WebSettings
from whatsapp.settings import WhatsAppSettings

# Every settings class in src/ (tests/repo/test_tests_ignore_dotenv.py checks none is left out).
SETTINGS_CLASSES: Final[tuple[type[BaseSettings], ...]] = (
    AvaSettings,
    BigQuerySettings,
    BotSettings,
    ClassifierSettings,
    LimitSettings,
    LoadSettings,
    Settings,
    WebSettings,
    WhatsAppSettings,
)
# Set by pytest itself for the phase it is in, and removed by it after.
PYTEST_OWN_NAME: Final = "PYTEST_CURRENT_TEST"


def stop_reading_dotenv() -> None:
    """No settings class reads a .env in the tests: a test gives it what it needs."""
    for settings_class in SETTINGS_CLASSES:
        settings_class.model_config["env_file"] = None


def _load_nothing(*_arguments: object, **_options: object) -> bool:
    """Takes whatever load_dotenv takes and loads nothing: False is its own "loaded none"."""
    return False


def stop_loading_dotenv() -> None:
    """Every later `from dotenv import load_dotenv` (dbt, Inspect) gets the no-op. Called at
    conftest import, before collection or a test imports either of them."""
    dotenv.load_dotenv = _load_nothing
    dotenv.main.load_dotenv = _load_nothing


def restore_environment(baseline: Mapping[str, str]) -> None:
    """os.environ back to `baseline`, keeping pytest's own name for the current test."""
    current_test = os.environ.get(PYTEST_OWN_NAME)
    os.environ.clear()
    os.environ.update(baseline)
    if current_test is not None:
        os.environ[PYTEST_OWN_NAME] = current_test
