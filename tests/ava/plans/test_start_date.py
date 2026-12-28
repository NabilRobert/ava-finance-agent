"""PLANS_START_ON as Ava and the web read it (src/ava/plans/start_date.py): blank means not
set, a date is a date, and a typo stops start-up and says how to write it."""

from datetime import date

import pytest
from pydantic import ValidationError

from ava.plans.start_date import BAD_START_DATE
from ava.settings import AvaSettings
from web.settings import WebSettings

type Side = type[AvaSettings] | type[WebSettings]
BOTH_SIDES: list[Side] = [AvaSettings, WebSettings]


def _read(monkeypatch: pytest.MonkeyPatch, settings: Side, written: str) -> date | None:
    monkeypatch.delenv("PLANS_START_ON", raising=False)
    monkeypatch.setenv("AVA_PLANS_START_ON", written)
    # No .env file: only what the test sets. The keyword is pydantic-settings' own, which
    # pyright doesn't see on the subclass.
    return settings(_env_file=None).plans_start_on  # pyright: ignore[reportCallIssue]


@pytest.mark.parametrize("settings", BOTH_SIDES)
@pytest.mark.parametrize("written", ["", "   "])
def test_a_blank_start_date_leaves_plans_off(
    monkeypatch: pytest.MonkeyPatch, settings: Side, written: str
) -> None:
    assert _read(monkeypatch, settings, written) is None


@pytest.mark.parametrize("settings", BOTH_SIDES)
def test_a_start_date_is_read_as_a_date(monkeypatch: pytest.MonkeyPatch, settings: Side) -> None:
    assert _read(monkeypatch, settings, " 2027-01-15 ") == date(2027, 1, 15)


@pytest.mark.parametrize("settings", BOTH_SIDES)
def test_a_mistyped_start_date_stops_start_up_and_says_how_to_write_it(
    monkeypatch: pytest.MonkeyPatch, settings: Side
) -> None:
    with pytest.raises(ValidationError, match=BAD_START_DATE):
        _read(monkeypatch, settings, "15/01/2027")
