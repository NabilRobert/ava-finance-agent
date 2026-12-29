"""The word bank for plan actions (D147): renewing, signing up and stopping, as people type
them in a chat in Indonesian, English and Japanese. Every sentence here is made up.

The questions are in test_plan_question_bank_questions.py, and what must never be read is
in test_plan_question_bank_not_caught.py."""

import pytest

from ava.parsing.plan_questions import (
    PlanMessage,
    PlanQuestion,
    PlanTopic,
    read_plan_message,
    read_plan_question,
)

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
    "balik ke gratis aja",
    # English
    "cancel my pribadi subscription",
    "cancel the plan",
    "downgrade my plan",
    "back to free plan",
    # Japanese
    "解約したい",
    "プランをキャンセルしたいです",
    "無料プランに戻したい",
    "サブスクを解約したい",
    "退会したいです",
]

# A "no" (no.txt) turns an action away, never into another act (D147): "gak perpanjang"
# isn't a stop. With a plan word it gets the menu, without one it isn't a plan message.
TURNED_AWAY_WITH_A_PLAN_WORD: list[str] = [
    "ga perpanjang paket",
    "gak usah perpanjang langganan",
    "ga mau langganan lagi",
    "gak lanjut langganan",
    "tidak mau langganan",
    "ga jadi langganan kak",
    "jangan perpanjang paket saya",
    "dont renew my plan",
]

TURNED_AWAY_WITHOUT_A_PLAN_WORD: list[str] = [
    "gak perpanjang",
    "nggak mau perpanjang",
    "gak jadi perpanjang",
    "tidak mau perpanjang lagi",
    "i don't want to renew",
    "更新しないです",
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


@pytest.mark.parametrize("text", TURNED_AWAY_WITH_A_PLAN_WORD)
def test_an_action_turned_away_beside_a_plan_word_gets_the_menu(text: str) -> None:
    assert read_plan_message(text) == PlanMessage(())


@pytest.mark.parametrize("text", TURNED_AWAY_WITHOUT_A_PLAN_WORD)
def test_an_action_turned_away_alone_is_not_a_plan_message(text: str) -> None:
    assert read_plan_message(text) is None
