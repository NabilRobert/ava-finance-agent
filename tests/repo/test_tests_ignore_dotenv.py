"""The tests never see a checkout's own .env (bug 123, tests/support/environment.py): no
settings class reads one, and what a test or a library puts in os.environ is gone by the
next test. Only made-up values here."""

import os
import re
from pathlib import Path

import pytest
from pydantic_settings import BaseSettings, DotEnvSettingsSource

from ..conftest import ENVIRONMENT_AT_START, REPO_ROOT
from ..support.environment import PYTEST_OWN_NAME, SETTINGS_CLASSES

SETTINGS_CLASS = re.compile(r"^class (\w+)\(BaseSettings\):", re.MULTILINE)
LEAKED_NAME = "AVA_ADMIN_TELEGRAM_ID"  # the name a real .env's load_dotenv left behind
FAKE_VALUE = "fake-value-from-a-test"


def _settings_class_names_in_src() -> set[str]:
    sources = (REPO_ROOT / "src").rglob("*.py")
    return {name for path in sources for name in SETTINGS_CLASS.findall(path.read_text())}


def _first_variable(settings_class: type[BaseSettings]) -> str:
    """The environment name its first field is read from: its alias, else prefix plus name."""
    name, field = next(iter(settings_class.model_fields.items()))
    if isinstance(field.validation_alias, str):
        return field.validation_alias
    prefix = str(settings_class.model_config.get("env_prefix") or "")
    return f"{prefix}{name}".upper()


def test_every_settings_class_in_src_is_kept_from_the_dotenv() -> None:
    assert _settings_class_names_in_src() == {each.__name__ for each in SETTINGS_CLASSES}


@pytest.mark.parametrize("settings_class", SETTINGS_CLASSES, ids=lambda each: each.__name__)
def test_a_dotenv_in_the_working_folder_reaches_no_settings_class(
    settings_class: type[BaseSettings], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env").write_text(f"{_first_variable(settings_class)}={FAKE_VALUE}\n")
    monkeypatch.chdir(tmp_path)
    assert DotEnvSettingsSource(settings_class)() == {}


@pytest.mark.usefixtures("away_from_the_checkout")
def test_away_from_the_checkout_runs_a_test_in_its_own_folder(tmp_path: Path) -> None:
    assert Path.cwd().samefile(tmp_path)  # find_dotenv looks up from here, not the checkout


@pytest.mark.parametrize("test_file", ["evals/test_evals.py", "pipeline/test_orchestration.py"])
def test_the_inspect_and_dbt_tests_run_away_from_the_checkout(test_file: str) -> None:
    source = (REPO_ROOT / "tests" / test_file).read_text()
    assert 'pytestmark = pytest.mark.usefixtures("away_from_the_checkout")' in source


def test_a_test_may_leave_a_name_in_the_environment() -> None:
    os.environ[LEAKED_NAME] = FAKE_VALUE  # as Inspect's or dbt's load_dotenv would
    assert os.environ[LEAKED_NAME] == FAKE_VALUE


def test_the_next_test_starts_with_the_environment_as_it_was() -> None:
    # Runs after the test above: pytest keeps a file's order.
    now = {name: value for name, value in os.environ.items() if name != PYTEST_OWN_NAME}
    assert LEAKED_NAME not in now
    assert now == ENVIRONMENT_AT_START


def _checkout_with_a_dotenv(root: Path) -> Path:
    """A made-up checkout: a .env at its root and transform/ under it, as dagster-dbt sees it."""
    (root / ".env").write_text(f"{LEAKED_NAME}={FAKE_VALUE}\n")
    transform = root / "transform"
    transform.mkdir()
    return transform


def test_dbt_inside_a_checkout_with_a_dotenv_leaves_the_environment_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # dagster-dbt runs dbt from transform/, and each dbt run starts by loading the .env it
    # finds up from there (dbtRunner.invoke), so a chdir away from the checkout cannot stop it.
    # --help, not --version: --version asks PyPI for the latest release.
    from dbt.cli.main import dbtRunner  # here, so collection still imports no dbt

    monkeypatch.chdir(_checkout_with_a_dotenv(tmp_path))
    dbtRunner().invoke(["--help"])  # pyright: ignore[reportUnknownMemberType] -- dbt leaves its **kwargs untyped
    assert LEAKED_NAME not in os.environ


def test_inspect_inside_a_checkout_with_a_dotenv_leaves_the_environment_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from inspect_ai._util.dotenv import init_dotenv  # what each eval calls first

    monkeypatch.chdir(_checkout_with_a_dotenv(tmp_path))
    init_dotenv()
    assert LEAKED_NAME not in os.environ
