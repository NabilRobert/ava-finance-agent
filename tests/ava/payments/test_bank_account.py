"""The account people pay to (D133) comes from the server's settings, all three or nothing,
and shows nowhere by accident. Every value here is made up."""

from pathlib import Path

import pytest
from pydantic import SecretStr

from ava.api.app import create_app
from ava.api.shared import AvaState
from ava.payments.bank import bank_account
from ava.payments.setup import payments_setup
from ava.settings import AvaSettings

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, MASTER_KEY
from ...support.payments import FAKE_NAME, FAKE_NUMBER, FAKE_PROVIDER
from ...support.scripted_model import failing_model, services_with

NAMES = ("BANK_NUMBER", "BANK_NAME", "BANK_PROVIDER")


def _settings(
    number: str | None = FAKE_NUMBER,
    name: str | None = FAKE_NAME,
    provider: str | None = FAKE_PROVIDER,
) -> AvaSettings:
    def secret(value: str | None) -> SecretStr | None:
        return None if value is None else SecretStr(value)

    return AvaSettings(
        caller_key=CALLER_KEY,
        master_key=MASTER_KEY,
        bank_number=secret(number),
        bank_name=secret(name),
        bank_provider=secret(provider),
    )


def test_the_account_is_shown_as_it_was_typed_leading_zeros_too() -> None:
    account = bank_account(_settings(number=f" {FAKE_NUMBER} "))
    assert account is not None
    shown = account.shown()
    assert (shown.number, shown.name, shown.provider) == (FAKE_NUMBER, FAKE_NAME, FAKE_PROVIDER)
    assert shown.qr_url is None


@pytest.mark.parametrize("missing", [None, "", "   ", "CHANGE_ME"])
def test_one_detail_missing_blank_or_a_placeholder_means_no_account(missing: str | None) -> None:
    assert bank_account(_settings(number=missing)) is None
    assert bank_account(_settings(name=missing)) is None
    assert bank_account(_settings(provider=missing)) is None


def test_printing_the_settings_or_the_account_shows_no_detail() -> None:
    settings = _settings()
    printed = f"{settings!r} {settings} {bank_account(settings)!r} {payments_setup(settings)}"
    for detail in (FAKE_NUMBER, FAKE_NAME, FAKE_PROVIDER):
        assert detail not in printed


def test_the_names_are_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in zip(NAMES, (FAKE_NUMBER, FAKE_NAME, FAKE_PROVIDER), strict=True):
        monkeypatch.setenv(name, value)
    account = bank_account(AvaSettings())
    assert account is not None
    assert account.shown().number == FAKE_NUMBER


def test_a_dotenv_in_the_working_folder_reaches_no_test(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = [f"{name}=from-a-made-up-dotenv" for name in NAMES]
    (tmp_path / ".env").write_text("\n".join(lines))
    monkeypatch.chdir(tmp_path)
    assert bank_account(AvaSettings()) is None


async def test_the_app_takes_the_account_from_its_settings(databases: Databases) -> None:
    app = create_app(_settings(), databases.app, services_with(failing_model()))
    state: AvaState = app.state.ava
    assert state.payments.account is not None
    assert state.payments.starts_on is None
