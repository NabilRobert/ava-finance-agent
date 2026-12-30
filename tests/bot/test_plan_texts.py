"""The plan answers' wording (D147, bot/plan_answer_texts/): the same cases in every
language, every placeholder one the code fills, the web's names as the web has them, and no
price on Telegram (D140)."""

import re
from pathlib import Path
from string import Formatter
from typing import get_args

import pytest

from ava_client.payments import MyPlanRequestJson, PlanJson, PlanRequestJson
from bot.language import Language
from bot.plan_answer_values import AnswerFacts, ChatWords, placeholder_values
from bot.plan_answers import texts_for
from bot.plan_texts import PlanState

LANGUAGES: tuple[Language, ...] = ("id", "en", "ja")
TEXTS_DIR = Path(__file__).parents[2] / "src" / "bot" / "plan_answer_texts"
REPO = Path(__file__).parents[2]
# "paket_page = "Paket"  # web/src/i18n/id/plan.ts plan.title"
NAME_LINE = re.compile(r'^(\w+) = "(.*)"\s+# (web/\S+) (\S+)$')
PRICE_PLACEHOLDERS = frozenset({"monthly", "amount"})
WORDS = ChatWords(web="web", report="lapor", delete="hapus data", undo="urungkan")

# Everything filled: a paid plan ending, a request with every day set, a contact.
PLAN: PlanJson = {
    "plan": "pribadi",
    "reason": "paid",
    "ends_on": "2027-03-31",
    "time_zone": "Asia/Jakarta",
    "questions": {"used": 1, "left": 299, "back_on": "2027-04-01"},
    "questions_today": {"used": 1, "left": 29, "back_on": "2027-03-02"},
    "receipts": {"used": 0, "left": 100, "back_on": "2027-04-01"},
    "frozen_on": "2027-04-04",
    "deleted_on": "2027-05-04",
    "payment_waiting": None,
    "is_free_month_used": False,
    "free_month_ends_on": None,
    "is_test_user": False,
}
REQUEST: PlanRequestJson = {
    "request_id": "00000000-0000-0000-0000-000000000001",
    "plan": "pribadi",
    "months": 3,
    "amount_minor": 120_000,
    "currency": "IDR",
    "state": "approved",
    "created_at": "2027-03-01T01:00:00+00:00",
    "reject_reason": "Nominalnya kurang",
    "code": "AB12CD",
    "starts_by": "2027-04-01",
    "first_day": "2027-04-01",
    "active_until": "2027-06-30",
    "returned_at": "2027-03-05T01:00:00+00:00",
    "proofs_left": 2,
}
MINE: MyPlanRequestJson = {
    "request": REQUEST,
    "has_email": True,
    "has_username": True,
    "has_telegram": True,
    "contact_number": None,
    "suggested_number": None,
    "can_remove_number": False,
    "operator_name": "Contoh Pengelola",
    "operator_contact": "pengelola@example.test",
    "can_pay": True,
    "pay_to": None,
    "choices": [
        {
            "months": 1,
            "amount_minor": 40_000,
            "currency": "IDR",
            "first_day": "2027-04-01",
            "ends_on": "2027-04-30",
        }
    ],
}


def _every_line(language: Language) -> list[tuple[str, str, str]]:
    """(where, variant, line) for every line of a language, the pointers included."""
    texts = texts_for(language)
    found: list[tuple[str, str, str]] = []
    for topic_name, topic in texts.topics.items():
        found.append((topic_name, "more", topic.more))
        for case_name, case in topic.cases.items():
            found += [(f"{topic_name}/{case_name}", key, line) for key, line in case.root.items()]
    return found


def _is_sub_variant(key: str, states: tuple[str, ...]) -> bool:
    """with_length, no_contact and the like: not the text, a state or a Telegram line."""
    return key not in {"text", "telegram", *states} and not key.startswith("telegram_")


def _placeholders(line: str) -> set[str]:
    return {field for _, field, _, _ in Formatter().parse(line) if field}


def test_every_language_has_the_same_topics_cases_and_variants() -> None:
    shapes = [
        {(where, variant) for where, variant, _ in _every_line(language)} for language in LANGUAGES
    ]
    assert shapes[0] == shapes[1] == shapes[2]


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_placeholder_is_one_the_code_fills(language: Language) -> None:
    facts = AnswerFacts(language, PLAN, MINE, WORDS, texts_for(language), months=3)
    filled = placeholder_values(facts)
    unknown = {
        (where, variant, name)
        for where, variant, line in _every_line(language)
        for name in _placeholders(line) - filled.keys()
    }
    assert unknown == set()


@pytest.mark.parametrize("language", LANGUAGES)
def test_telegram_lines_name_no_price_or_amount(language: Language) -> None:
    priced = {
        (where, variant)
        for where, variant, line in _every_line(language)
        if variant.startswith("telegram") and _placeholders(line) & PRICE_PLACEHOLDERS
    }
    assert priced == set()


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_line_telegram_picks_names_a_price(language: Language) -> None:
    every_state: tuple[PlanState, ...] = get_args(PlanState.__value__)
    states: list[tuple[PlanState, ...]] = [(), *[(state,) for state in every_state]]
    priced: set[str] = set()
    for topic_name, topic in texts_for(language).topics.items():
        for case_name, case in topic.cases.items():
            subs = tuple(key for key in case.root if _is_sub_variant(key, every_state))
            for state in states:
                line = case.line(state, "telegram", subs)
                if _placeholders(line) & PRICE_PLACEHOLDERS:
                    priced.add(f"{topic_name}/{case_name}")
    assert priced == set()


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_web_names_are_the_webs_own(language: Language) -> None:
    """The chats can't import the web's TypeScript, so each name is checked against it."""
    rows = [
        NAME_LINE.match(line) for line in (TEXTS_DIR / f"{language}.toml").read_text().splitlines()
    ]
    named = [row for row in rows if row is not None]
    assert len(named) == len(texts_for(language).names)
    for row in named:
        _, value, file, key = row.groups()
        last = key.rsplit(".", 1)[-1]
        assert f"{last}: '{value}'" in (REPO / file).read_text(), f"{file} {key} != {value!r}"
