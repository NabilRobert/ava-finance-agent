"""The word bank for plan actions (D147): renewing, signing up and stopping, as people type
them in a chat in Indonesian, English and Japanese. Every sentence here is made up.

The questions are in test_plan_question_bank_questions.py, and what must never be read is
in test_plan_question_bank_not_caught.py."""

import pytest

from ava.parsing.plan_questions import PlanQuestion, PlanTopic, read_plan_question

RENEW: list[tuple[str, int | None]] = [
    # Indonesian
    ("kak mau perpanjang paket dong", None),
    ("perpanjng lngganan 3 bulan", 3),
    ("gimana cara perpanjang", None),
    ("perpanjang langganan setahun dong min", 12),
    ("bisa gk perpanjang paket 12 bulan", 12),
    ("perpanjang langganan pribadi 3 bulan", 3),
    ("lanjutin langganan kak", None),
    ("mau memperpanjang paket pribadi", None),
    ("perpanjangan paket gimana", None),
    ("tolong diperpanjang paketnya ya", None),
    ("lanjut paket 6 bulan", 6),
    ("panjangin langganan sebulan lagi", 1),
    ("perpanjang pkt enam bulan", 6),
    ("renew paket 3 bulan min", 3),
    # English
    ("renew my plan for 3 months", 3),
    ("can i extend my subscription a year", 12),
    ("i wanna keep my subscription", None),
    ("continue my plan pls", None),
    ("renew pls", None),
    ("how do i renew my plan", None),
    ("extend my pribadi plan six months", 6),
    ("renewal", None),
    ("subscribe again for 3 months", 3),
    ("resubscribe", None),
    # Japanese
    ("契約を更新したい", None),
    ("プランを延長したい", None),
    ("サブスクを続けたい", None),
    ("6か月プランを更新", 6),
    ("半年プランを延長したいです", 6),
    ("更新", None),
    ("継続したいです", None),
    ("再契約したい", None),
]

SIGN_UP: list[tuple[str, int | None]] = [
    # Indonesian
    ("mau langganan pribadi", None),
    ("gimana cara upgrade ke pribadi", None),
    ("mau berlangganan pribadi 3 bulan", 3),
    ("dari gratis ke pribadi gimana", None),
    ("pengen langganan kak", None),
    ("cara langganan gimana min", None),
    ("beli paket pribadi setahun", 12),
    ("ganti ke pribadi dong", None),
    ("upgrade akun ke pribadi", None),
    ("daftar pribadi 6 bulan", 6),
    ("upgrade paket", None),
    ("pindah ke pribadi sebulan", 1),
    ("ingin langganan paket pribadi", None),
    # English
    ("how do i upgrade to pribadi", None),
    ("sign up for pribadi 6 months", 6),
    ("i want to subscribe", None),
    ("switch to pribadi pls", None),
    ("get a plan for one year", 12),
    ("from free to pribadi", None),
    ("upgrade my account", None),
    ("buy a plan", None),
    ("signup", None),
    ("can i upgrade my plan", None),
    # Japanese
    ("pribadiにしたいです", None),
    ("有料プランに加入したい", None),
    ("プランに申し込みたい", None),
    ("有料プランにしたい", None),
    ("契約したいです", None),
    ("pribadiに申し込みたい", None),
    ("アップグレードしたい", None),
    ("12ヶ月プランに申し込み", 12),
]

STOP: list[str] = [
    # Indonesian
    "berhenti langganan",
    "stop langganan pribadi",
    "batalin paket aku",
    "batalkan langganan dong kak",
    "berhenti",
    "jangan perpanjang paket saya",
    "tidak mau perpanjang lagi",
    "balik ke gratis aja",
    # English
    "cancel my pribadi subscription",
    "cancel the plan",
    "i don't want to renew",
    "unsubscribe",
    "downgrade my plan",
    "back to free plan",
    "dont renew my plan",
    # Japanese
    "解約したい",
    "プランをキャンセルしたいです",
    "更新しないです",
    "無料プランに戻したい",
    "サブスクを解約したい",
    "退会したいです",
]

# "gak", "ga" and "nggak" only carry a question ("bisa gak"), so each "no" form is a phrase
# of its own: without it, the action it turns down is what would be read.
SAID_WITH_A_NO: list[str] = [
    "gak perpanjang",
    "ga perpanjang paket",
    "nggak mau perpanjang",
    "gak jadi perpanjang",
    "gak usah perpanjang langganan",
    "ga mau langganan lagi",
    "gak lanjut langganan",
    "tidak mau langganan",
    "ga jadi langganan kak",
]


@pytest.mark.parametrize(("text", "months"), RENEW)
def test_a_renewal_is_read_with_its_length(text: str, months: int | None) -> None:
    assert read_plan_question(text) == PlanQuestion(PlanTopic.RENEW, months)


@pytest.mark.parametrize(("text", "months"), SIGN_UP)
def test_a_sign_up_is_read_with_its_length(text: str, months: int | None) -> None:
    assert read_plan_question(text) == PlanQuestion(PlanTopic.SIGN_UP, months)


@pytest.mark.parametrize("text", STOP)
def test_stopping_a_plan_is_read_as_stop(text: str) -> None:
    assert read_plan_question(text) == PlanQuestion(PlanTopic.STOP, None)


@pytest.mark.parametrize("text", SAID_WITH_A_NO)
def test_renewing_or_subscribing_said_with_a_no_is_read_as_stop(text: str) -> None:
    assert read_plan_question(text) == PlanQuestion(PlanTopic.STOP, None)
