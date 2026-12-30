"""The plans' refusals in chat (src/bot/limit_lines.py, D129), on Telegram and WhatsApp alike:
what ran out, the day it comes back in the person's language, and that entries still save.
Never a word about paying."""

from collections.abc import Mapping

import httpx
import pytest

from ava.parsing.plan_words import PLAN_WORDS
from bot.answers import refusal_line
from bot.frozen import InChat
from bot.language import Language
from bot.limit_lines import back_on_text, photo_refused_line, refusal_of
from bot.replies import LINES

ENGLISH = InChat("en", "telegram")
QUESTIONS_USED = {"status": "refused", "reason": "question_limit", "back_on": "2027-03-11"}
PHOTOS_USED = {"status": "refused", "reason": "receipt_limit", "back_on": "2027-04-01"}


@pytest.mark.parametrize(
    ("language", "day"),
    [("en", "11 March 2027"), ("id", "11 Maret 2027"), ("ja", "2027年3月11日")],
)
def test_the_day_questions_come_back_is_written_in_the_persons_language(
    language: Language, day: str
) -> None:
    assert back_on_text(QUESTIONS_USED, language) == day
    assert day in refusal_line(QUESTIONS_USED, LINES[language], InChat(language, "telegram"))


@pytest.mark.parametrize("language", ["en", "id", "ja"])
def test_no_plan_refusal_speaks_of_paying(language: Language) -> None:
    lines = LINES[language]
    said = refusal_line(QUESTIONS_USED, lines, InChat(language, "telegram")) + str(
        photo_refused_line(PHOTOS_USED, lines, language)
    )
    for word in ("Rp", "bayar", "pay", "price", "harga", "支払", "料金"):
        assert word not in said


@pytest.mark.parametrize("language", ["en", "id", "ja"])
def test_a_question_refusal_tells_the_chat_s_plan_word(language: Language) -> None:
    """D147: the plan word shows the plan and the others; it says nothing about paying."""
    word = PLAN_WORDS[language][0]
    said = refusal_line(QUESTIONS_USED, LINES[language], InChat(language, "telegram"))
    assert f"“{word}”" in said or f"「{word}」" in said  # quoted, as a word to send


def test_a_question_refusal_says_entries_still_save() -> None:
    assert "entries still save" in refusal_line(QUESTIONS_USED, LINES["en"], ENGLISH)


@pytest.mark.parametrize(
    "refusal",
    [
        {"reason": "question_limit"},  # no day: an older Yosan, or a broken answer
        {"reason": "question_limit", "back_on": "not a day"},
    ],
)
def test_a_question_refusal_with_no_day_keeps_a_sentence_with_no_gap(
    refusal: Mapping[str, object],
) -> None:
    said = refusal_line(refusal, LINES["en"], ENGLISH)
    assert "{day}" not in said and said == LINES["en"].answer_failed


def test_a_photo_past_the_months_photos_says_when_they_are_back() -> None:
    said = photo_refused_line(PHOTOS_USED, LINES["en"], "en")
    assert said is not None and "1 April 2027" in said and "entry is saved" in said


def test_another_photo_refusal_keeps_the_line_it_had() -> None:
    assert photo_refused_line({"reason": "rate_limited"}, LINES["en"], "en") is None


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (httpx.Response(429, json=PHOTOS_USED), "receipt_limit"),
        (httpx.Response(200, json={"attachment_id": "a"}), None),
        (httpx.Response(502, text="<html>bad gateway</html>"), None),
        (httpx.Response(500, json=["not", "an", "object"]), None),
        (None, None),
    ],
)
def test_a_refused_attach_is_read_from_its_answer(
    response: httpx.Response | None, reason: str | None
) -> None:
    assert refusal_of(response).get("reason") == reason
