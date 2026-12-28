"""A plan email's words (src/ava/plans/plan_email_words.py, D138): every kind in every
language with a line on why it came, its day written out, Gratis's numbers from the
catalogue, and a link to the Paket page; the approved email names no day and no code."""

from datetime import date
from typing import get_args

import pytest

from ava.agreement import Language
from ava.plans.plan_email_words import PLAN_EMAILS, WHY_THIS_EMAIL, plan_email_parts
from ava.signin.email_sender import PlanEmail, PlanEmailKind
from ava.signin.resend_sender import resend_plan

WEB_URL = "https://yosan.example"
DAY = date(2027, 3, 20)


@pytest.mark.parametrize("language", get_args(Language))
def test_every_kind_has_its_words_in_every_language(language: Language) -> None:
    assert set(PLAN_EMAILS[language]) == set(get_args(PlanEmailKind.__value__))
    for kind, words in PLAN_EMAILS[language].items():
        parts = plan_email_parts(PlanEmail("a@example.com", language, kind, DAY), WEB_URL)
        assert words.highlight in parts.headline and "{" not in parts.text
        assert WHY_THIS_EMAIL[language] in parts.text


def test_the_end_s_day_is_written_out() -> None:
    parts = plan_email_parts(PlanEmail("a@example.com", "id", "ends_soon", DAY), WEB_URL)
    assert "Paket Pribadimu berakhir 20 Maret 2027." in parts.text


def test_gratis_says_the_catalogue_s_numbers() -> None:
    parts = plan_email_parts(PlanEmail("a@example.com", "en", "on_gratis", None), WEB_URL)
    assert "3 AI questions a day and send 10 receipt photos a month" in parts.text


def test_the_email_links_to_the_paket_page() -> None:
    sent = resend_plan(PlanEmail("a@example.com", "en", "approved", None), WEB_URL)
    assert f"{WEB_URL}/plan" in sent["text"] and f'href="{WEB_URL}/plan"' in sent["html"]
    assert sent["to"] == ["a@example.com"] and sent["subject"] == "Your payment was approved"
