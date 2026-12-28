"""Which names the admin sees (src/ava/people/shown_names.py, D48, D144): the tag always,
Telegram's name and @username from v5, the Yosan username from v11, labelled in that order."""

import uuid

from ava.agreement import NAMES_SHOWN_FROM_VERSION, USERNAMES_SHOWN_FROM_VERSION
from ava.people.shown_names import shown_name, shown_name_line

PERSON = uuid.UUID("a1b2c3d4-0000-4000-8000-000000000000")


def _line(version: int, username: str | None = "citra2") -> str:
    return shown_name_line(shown_name(PERSON, username, "Citra", "citra_tg", version))


def test_from_v11_the_admin_sees_both_usernames_labelled_yosan_first() -> None:
    line = _line(USERNAMES_SHOWN_FROM_VERSION)
    assert line == "Yosan: citra2 · Telegram: Citra @citra_tg · #a1b2c3"


def test_before_v11_the_yosan_username_stays_hidden() -> None:
    line = _line(USERNAMES_SHOWN_FROM_VERSION - 1)
    assert line == "Telegram: Citra @citra_tg · #a1b2c3"


def test_before_v5_only_the_tag_shows() -> None:
    assert _line(NAMES_SHOWN_FROM_VERSION - 1) == "#a1b2c3"


def test_someone_with_no_username_yet_shows_their_telegram_names() -> None:
    assert _line(USERNAMES_SHOWN_FROM_VERSION, None) == "Telegram: Citra @citra_tg · #a1b2c3"


def test_a_line_break_in_a_telegram_name_never_makes_a_line_of_its_own() -> None:
    shown = shown_name(PERSON, None, "Citra\nAdmin:  approved", None, USERNAMES_SHOWN_FROM_VERSION)
    assert shown_name_line(shown) == "Telegram: Citra Admin: approved · #a1b2c3"
