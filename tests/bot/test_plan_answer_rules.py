"""Approved rules a plan answer must say in full (D147, the plan answers' review §5), in
Indonesian and English: a paused account gets no days back (R13), and a transfer from abroad
must arrive in rupiah (R15), with the amount left to the Paket page (D140)."""

import pytest

from bot.language import Language
from bot.plan_answers import texts_for

RULES: list[tuple[Language, str, str, str]] = [
    ("id", "paused", "paid_while_paused", "Hari paket tidak ditambah selama akun dihentikan"),
    ("en", "paused", "paid_while_paused", "Plan days aren't added back while an account is paused"),
    ("id", "how_to_pay", "abroad", "dalam rupiah"),
    ("en", "how_to_pay", "abroad", "in rupiah"),
]


@pytest.mark.parametrize(("language", "topic", "case", "rule"), RULES)
def test_a_case_says_its_approved_rule(
    language: Language, topic: str, case: str, rule: str
) -> None:
    line = texts_for(language).topics[topic].cases[case].line((), "whatsapp", ())
    assert rule in line


@pytest.mark.parametrize("language", ["id", "en"])
def test_paying_from_abroad_names_no_amount(language: Language) -> None:
    line = texts_for(language).topics["how_to_pay"].cases["abroad"].line((), "whatsapp", ())
    assert "{amount}" not in line
