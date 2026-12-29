"""Plan questions read by code (D147): every word must be known, a price is always an entry,
and an action word alone counts only as the whole message, but for a length."""

import re

import pytest

from ava.ask.plain_tokens import Token
from ava.parsing.plan_question_lexicon import LANGUAGES, add_word, months_words, word_lines
from ava.parsing.plan_questions import (
    PlanQuestion,
    PlanTopic,
    read_plan_length,
    read_plan_question,
)


@pytest.mark.parametrize(
    ("text", "topic"),
    [
        ("brp harga paket", PlanTopic.PRICE),
        ("paket saya apa?", PlanTopic.STATUS),
        ("sampai kapan paket saya", PlanTopic.STATUS),
        ("nomor rekening yosan", PlanTopic.HOW_TO_PAY),
        ("bukti transfer udah masuk belum", PlanTopic.PAYMENT_CHECK),
        ("kode paket saya", PlanTopic.CODE),
        ("minta refund dong", PlanTopic.MONEY_BACK),
        ("berhenti langganan dong", PlanTopic.STOP),
        ("upgrade ke pribadi", PlanTopic.SIGN_UP),
        ("how much is the pribadi plan", PlanTopic.PRICE),
        ("where do i pay for my plan", PlanTopic.HOW_TO_PAY),
        ("cancel my subscription", PlanTopic.STOP),
        ("プランを更新したい", PlanTopic.RENEW),
        ("有料プランの料金", PlanTopic.PRICE),
        ("プランはいつまで", PlanTopic.STATUS),
    ],
)
def test_a_plan_question_in_each_language_is_read_as_its_topic(text: str, topic: PlanTopic) -> None:
    assert read_plan_question(text) == PlanQuestion(topic, None)


@pytest.mark.parametrize(
    ("text", "question"),
    [
        ("extend my plan 3 months", PlanQuestion(PlanTopic.RENEW, 3)),
        ("perpanjang paket tiga bulan", PlanQuestion(PlanTopic.RENEW, 3)),
        ("harga paket setahun", PlanQuestion(PlanTopic.PRICE, 12)),
        ("6ヶ月プランを延長", PlanQuestion(PlanTopic.RENEW, 6)),
        ("1年 プラン 更新", PlanQuestion(PlanTopic.RENEW, 12)),
    ],
)
def test_a_length_is_read_as_months_as_said(text: str, question: PlanQuestion) -> None:
    assert read_plan_question(text) == question


@pytest.mark.parametrize(
    "text", ["langganan 40000", "paket 40rb", "bayar paket 40.000", "perpanjang paket 3"]
)
def test_a_price_or_a_bare_number_is_never_a_plan_question(text: str) -> None:
    assert read_plan_question(text) is None


@pytest.mark.parametrize(
    ("text", "question"),
    [
        ("perpanjang", PlanQuestion(PlanTopic.RENEW, None)),
        ("perpanjang dong", PlanQuestion(PlanTopic.RENEW, None)),
        ("refund", PlanQuestion(PlanTopic.MONEY_BACK, None)),
        ("perpanjang 3 bulan", PlanQuestion(PlanTopic.RENEW, 3)),
        ("renew 3 months", PlanQuestion(PlanTopic.RENEW, 3)),
        ("perpanjang 40000", None),
        ("refund 3 bulan", None),
    ],
)
def test_an_action_word_counts_only_as_the_whole_message_but_for_a_length(
    text: str, question: PlanQuestion | None
) -> None:
    assert read_plan_question(text) == question


@pytest.mark.parametrize(
    "text",
    [
        "perpanjang stnk",
        "langganan netflix",
        "paket data",
        "refund tokopedia",
        "berapa pengeluaran langganan bulan ini",
        "i paid 50k for lunch",
    ],
)
def test_something_else_named_is_not_a_plan_question(text: str) -> None:
    assert read_plan_question(text) is None


@pytest.mark.parametrize("text", ["paket", "plan", "プラン", "", "   "])
def test_the_plan_word_alone_or_nothing_is_not_a_question(text: str) -> None:
    assert read_plan_question(text) is None


@pytest.mark.parametrize(
    ("text", "months"),
    [
        ("3 bulan", 3),
        ("setahun", 12),
        ("半年", 6),
        ("3", None),
        ("perpanjang 3 bulan", None),
        ("3 bulan 6 bulan", None),
        ("", None),
    ],
)
def test_a_length_alone_is_read_as_its_months(text: str, months: int | None) -> None:
    assert read_plan_length(text) == months


def test_a_question_beats_an_action_it_names() -> None:
    assert read_plan_question("cara bayar perpanjang paket") == PlanQuestion(
        PlanTopic.HOW_TO_PAY, None
    )


@pytest.mark.parametrize(
    "text", ["harga cara bayar paket", "perpanjang berhenti langganan", "upgrade renew my plan"]
)
def test_two_questions_or_two_actions_get_no_answer(text: str) -> None:
    assert read_plan_question(text) is None


@pytest.mark.parametrize("text", ["status paket 3 bulan", "perpanjang paket 3 bulan 6 bulan"])
def test_a_length_where_none_fits_or_two_lengths_get_no_answer(text: str) -> None:
    assert read_plan_question(text) is None


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("topic", list(PlanTopic))
def test_every_topic_has_words_in_every_language(language: str, topic: PlanTopic) -> None:
    assert word_lines(language, topic.value)


def test_a_phrase_with_two_meanings_fails_loading_and_names_it() -> None:
    lexicon = {"harga": Token("plan_topic", PlanTopic.PRICE)}
    with pytest.raises(ValueError, match="'harga'"):
        add_word(lexicon, "harga", Token("plan_topic", PlanTopic.CODE))


def test_a_length_line_without_its_months_fails_loading_and_says_how_to_write_it() -> None:
    with pytest.raises(
        ValueError, match=re.escape("id/lengths.txt: 'setahun' must read 'word = months'")
    ):
        months_words(["setahun"], "id/lengths.txt")
