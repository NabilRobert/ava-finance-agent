"""A plan email's words (src/ava/plans/plan_email_words.py, D138, D160): every kind in every
language with a line on why it came and a link to the Paket page; a reminder says what the
chats' reminder says; the approved email names no day and no code."""

from datetime import date
from typing import get_args

import pytest

from ava.agreement import Language
from ava.plans.plan_email_words import PLAN_EMAILS, WHY_THIS_EMAIL, plan_email_parts
from ava.signin.email_sender import PlanEmail, PlanEmailDays, PlanEmailKind
from ava.signin.resend_sender import resend_plan
from ava_client.plan_reminders import PlanReminderJson, ReminderKindName
from bot.ending_lines import NOTHING_TO_DO, ending_text
from bot.plan_chat import SignUpHere

WEB_URL = "https://yosan.example"
# Free until 4 March, extra days 5 to 7 March, frozen from 8 March, deleted 7 April.
DELETED_ON = date(2027, 4, 7)
DAYS = PlanEmailDays(date(2027, 3, 4), date(2027, 3, 8), DELETED_ON)
NO_WAY_ON = SignUpHere("", "")  # the email has its link instead of the chats' last sentence
SHARED_KINDS: tuple[ReminderKindName, ...] = (
    "ends_soon",
    "last_day",
    "extra_day",
    "last_extra_day",
    "before_deletion",
    "plan_started",
    "active_again",
)


def _body(email: PlanEmail) -> str:
    """The email's own paragraph, after the headline."""
    return plan_email_parts(email, WEB_URL).text.split("\n\n")[1]


@pytest.mark.parametrize("language", get_args(Language))
def test_every_kind_has_its_words_in_every_language(language: Language) -> None:
    assert set(PLAN_EMAILS[language]) == set(get_args(PlanEmailKind.__value__))
    for kind, words in PLAN_EMAILS[language].items():
        parts = plan_email_parts(PlanEmail("a@example.com", language, kind, DAYS), WEB_URL)
        assert words.highlight in parts.headline
        assert "{" not in parts.text and "Gratis" not in parts.text
        assert WHY_THIS_EMAIL[language] in parts.text


@pytest.mark.parametrize("is_free_month_used", [False, True])
@pytest.mark.parametrize("kind", SHARED_KINDS)
@pytest.mark.parametrize("language", get_args(Language))
def test_a_reminder_says_the_same_by_email_as_in_the_chats(
    language: Language, kind: ReminderKindName, is_free_month_used: bool
) -> None:
    assert kind != "on_gratis"  # owed to no one, and it has no email (D160)
    reminder = PlanReminderJson(
        kind=kind,
        ends_on=DAYS.ends_on.isoformat(),
        gratis_on=DAYS.frozen_on.isoformat(),
        frozen_on=DAYS.frozen_on.isoformat(),
        deleted_on=DELETED_ON.isoformat(),
        turned_down_at=None,
        is_free_month_used=is_free_month_used,
    )
    email = PlanEmail("a@example.com", language, kind, DAYS, is_free_month_used)
    said = ending_text(reminder, language, "", NO_WAY_ON, is_free_month_used)
    assert _body(email) == (said if kind in NOTHING_TO_DO else said.rstrip())


def test_the_last_warning_names_the_deletion_day_in_its_subject() -> None:
    parts = plan_email_parts(PlanEmail("a@example.com", "id", "before_deletion", DAYS), WEB_URL)
    assert parts.subject == "Akun Yosan-mu akan dihapus 7 April 2027"


def test_the_email_links_to_the_paket_page() -> None:
    sent = resend_plan(PlanEmail("a@example.com", "id", "last_day", DAYS), WEB_URL)
    assert f"Buka halaman Paket: {WEB_URL}/plan" in sent["text"]
    assert f'href="{WEB_URL}/plan"' in sent["html"]
    assert sent["to"] == ["a@example.com"]


def test_the_approved_email_names_no_day() -> None:
    sent = resend_plan(PlanEmail("a@example.com", "en", "approved", None), WEB_URL)
    assert sent["subject"] == "Your payment was approved"
