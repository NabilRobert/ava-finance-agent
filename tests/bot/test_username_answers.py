"""What both chats answer about a username (bot/username_chat.py, bot/username_lines.py,
D144), from Ava's answers alone: every outcome in the design's words, a free name offered
with each problem, and every language filling every line."""

from typing import get_args

import pytest

from ava_client.usernames import SaveOutcome, UsernameProblem, UsernameSavedResponse
from bot.language import Language
from bot.username_chat import UsernameAnswer, question_text, saved_answer
from bot.username_lines import USERNAME_LINES

EN = USERNAME_LINES["en"]


def _saved(
    outcome: SaveOutcome = "invalid",
    problem: UsernameProblem | None = None,
    username: str | None = None,
    next_change_on: str | None = None,
) -> UsernameSavedResponse:
    """Ava's answer to a save, offering citra2."""
    return {
        "outcome": outcome,
        "username": username,
        "problem": problem,
        "suggestion": "citra2",
        "next_change_on": next_change_on,
    }


def test_a_taken_name_names_it_and_offers_the_free_one() -> None:
    answer = saved_answer(_saved(outcome="taken"), "citra", "en")
    assert answer == UsernameAnswer("citra is taken. Try citra2: send username citra2", "citra2")


FORMAT_PROBLEMS: list[UsernameProblem] = [
    "too_short",
    "too_long",
    "not_a_letter_first",
    "bad_characters",
]


@pytest.mark.parametrize("problem", FORMAT_PROBLEMS)
def test_any_break_of_the_format_says_the_whole_rule(problem: UsernameProblem) -> None:
    answer = saved_answer(_saved(problem=problem), "x", "en")
    assert answer.text.startswith("A username has 3 to 20 characters")
    assert answer.offered == "citra2"


def test_a_refused_word_offers_another() -> None:
    answer = saved_answer(_saved(problem="refused"), "yosan", "en")
    assert answer == UsernameAnswer("That username can't be used. Try citra2.", "citra2")


def test_the_change_limit_names_the_day_it_ends() -> None:
    saved = _saved(outcome="change_limit", username="citra", next_change_on="2027-01-20")
    answer = saved_answer(saved, "wulan", "en")
    assert answer.text.startswith("You've changed your username 3 times in 30 days.")
    assert "2027" in answer.text
    assert answer.offered is None


def test_the_first_ask_is_the_notice_and_a_later_one_the_reminder() -> None:
    first, later = question_text("citra", False, "en"), question_text("citra", True, "en")
    assert (first, later) == (
        EN.notice.format(suggestion="citra"),
        EN.reminder.format(suggestion="citra"),
    )


@pytest.mark.parametrize("language", get_args(Language))
def test_every_language_fills_every_line(language: Language) -> None:
    lines = USERNAME_LINES[language]
    values = {"suggestion": "s", "username": "u", "min": 3, "max": 20, "count": 3, "days": 30}
    for text in vars(lines).values():
        filled = text.format(day="d", **values)
        assert "{" not in filled and filled.strip()
