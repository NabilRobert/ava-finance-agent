"""Approved rules a plan answer must say in full (D147, the plan answers' review §5), in
Indonesian and English: a paused account gets no days back (R13), and a transfer from abroad
must arrive in rupiah (R15), with the amount left to the Paket page (D140). Since the contact
number (D153), sign-up names it and says what it is for, and the safety answers say the
operator may write to it while the only account to pay is still the Paket page's."""

import pytest

from bot.language import Language
from bot.plan_answers import texts_for
from bot.plan_texts import PlanState

RULES: list[tuple[Language, str, str, str]] = [
    ("id", "paused", "paid_while_paused", "Hari paket tidak ditambah selama akun dihentikan"),
    ("en", "paused", "paid_while_paused", "Plan days aren't added back while an account is paused"),
    ("id", "how_to_pay", "abroad", "dalam rupiah"),
    ("en", "how_to_pay", "abroad", "in rupiah"),
    ("id", "sign_up", "steps", "isi nomor WhatsApp atau HP-mu"),
    ("en", "sign_up", "steps", "give your WhatsApp or phone number"),
    ("id", "sign_up", "why_email", "hanya dipakai pengelola untuk menghubungimu"),
    ("en", "sign_up", "why_email", "only the operator uses it, to reach you"),
    ("id", "safety", "real_account", "Pengelola bisa menghubungimu di nomor kontakmu"),
    ("en", "safety", "real_account", "The operator may contact you at your contact number"),
    ("id", "safety", "money_request", "pengelola bisa menghubungimu di nomor kontakmu"),
    ("en", "safety", "money_request", "the operator may contact you at your contact number"),
]

# The safety answers stay short enough to read before acting on a message (D153).
MOST_SAFETY_CHARACTERS = 300
FROZEN_STATES: list[tuple[PlanState, ...]] = [
    ("unpaid",),
    ("waiting_payment", "unpaid"),
    ("rejected", "unpaid"),
]
SAFETY_CASES = ["real_account", "money_request"]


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


@pytest.mark.parametrize("language", ["id", "en"])
def test_signing_up_on_telegram_also_names_the_contact_number(language: Language) -> None:
    line = texts_for(language).topics["sign_up"].cases["steps"].line((), "telegram", ())
    assert ("nomor WhatsApp atau HP" if language == "id" else "phone number") in line


@pytest.mark.parametrize("language", ["id", "en"])
@pytest.mark.parametrize("case", SAFETY_CASES)
def test_a_safety_answer_says_whoever_writes_and_stays_short(language: Language, case: str) -> None:
    line = texts_for(language).topics["safety"].cases[case].line((), "whatsapp", ())
    assert ("siapa pun yang menulis" if language == "id" else "whoever writes") in line.lower()
    assert ("PIN, atau OTP" if language == "id" else "PIN or OTP") in line
    assert len(line) <= MOST_SAFETY_CHARACTERS


@pytest.mark.parametrize("language", ["id", "en", "ja"])
@pytest.mark.parametrize("states", FROZEN_STATES)
def test_no_answer_to_a_frozen_person_needs_a_deletion_day(
    language: Language, states: tuple[PlanState, ...]
) -> None:
    """There may be none to name (D160): `on_deletion_day` can be left out, `deleted_on` can't."""
    needs_a_day = [
        (topic, case)
        for topic, texts in texts_for(language).topics.items()
        for case, variants in texts.cases.items()
        if "{deleted_on}" in variants.line(states, "whatsapp", ())
    ]
    assert needs_a_day == []
