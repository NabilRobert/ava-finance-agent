"""How the plan reader puts words together (D147): a "no" turns an action away, a plan word
can sit inside a phrase, "+" words need a plan word, several cases or topics in one
message, and clear names among unknown words. Indonesian first. Every sentence is made up."""

import pytest

from ava.parsing.plan_questions import (
    PlanMessage,
    PlanQuestion,
    PlanTopic,
    read_plan_message,
    read_plan_question,
)

T = PlanTopic
MENU = PlanMessage(())

# A refused action is never the act: the menu beside a plan word, else not a plan message.
REFUSED_BESIDE_A_PLAN_WORD: list[str] = [
    "jangan perpanjang paket",
    "belum mau langganan",
    "gamau perpanjang langganan",
    "ogah upgrade paket",
    "gausah perpanjang paket",
    "ndak jadi langganan",
    "don't renew my plan",
    "i won't renew my subscription",
    "プランを延長しない",
    "プランの更新はいらない",
]

REFUSED_ALONE: list[str] = [
    "gak mau upgrade",
    "belum mau perpanjang",
    "jangan perpanjang",
    "males perpanjang",
    "don't renew",
    "延長しない",
]

# Beside a question a "no" changes nothing: it is part of what is asked.
A_NO_IN_A_QUESTION: list[tuple[str, PlanTopic, tuple[str, ...]]] = [
    ("bukti transfer udah masuk belum", T.PAYMENT_CHECK, ()),
    ("kok paket belum aktif", T.PAYMENT_CHECK, ()),
    ("kalau gak bayar gimana", T.STOP, ("expire",)),
    ("kok gak bisa bayar", T.WEB_ACCESS, ("not_open",)),
    ("email konfirmasi belum masuk", T.PAYMENT_CHECK, ("email",)),
    ("didn't get the email", T.PAYMENT_CHECK, ("email",)),
    ("メールが届かない", T.PAYMENT_CHECK, ("email",)),
]

# "+" words are other things alone ("daftar" is a list, "登録" an entry).
NEEDS_A_PLAN_WORD: list[tuple[str, str, PlanTopic]] = [
    ("daftar", "daftar paket pribadi", T.SIGN_UP),
    ("lanjutkan", "lanjutkan langganan", T.RENEW),
    ("unsubscribe", "unsubscribe my plan", T.STOP),
    ("登録", "プランに登録したい", T.SIGN_UP),
]


@pytest.mark.parametrize("text", REFUSED_BESIDE_A_PLAN_WORD)
def test_a_refused_action_beside_a_plan_word_gets_the_menu(text: str) -> None:
    assert read_plan_message(text) == MENU


@pytest.mark.parametrize("text", REFUSED_ALONE)
def test_a_refused_action_alone_is_not_a_plan_message(text: str) -> None:
    assert read_plan_message(text) is None


@pytest.mark.parametrize(("text", "topic", "details"), A_NO_IN_A_QUESTION)
def test_a_no_inside_a_question_leaves_the_question(
    text: str, topic: PlanTopic, details: tuple[str, ...]
) -> None:
    assert read_plan_question(text) == PlanQuestion(topic, None, details)


@pytest.mark.parametrize(("alone", "with_a_plan_word", "topic"), NEEDS_A_PLAN_WORD)
def test_a_plus_word_reads_only_beside_a_plan_word(
    alone: str, with_a_plan_word: str, topic: PlanTopic
) -> None:
    assert read_plan_message(alone) is None
    assert read_plan_question(with_a_plan_word) == PlanQuestion(topic, None)


@pytest.mark.parametrize(
    ("text", "topic"),
    [("harga paket perpanjang", T.PRICE), ("bisa refund langganan pribadi", T.MONEY_BACK)],
)
def test_a_plan_word_inside_a_phrase_still_counts(text: str, topic: PlanTopic) -> None:
    assert read_plan_question(text) == PlanQuestion(topic, None)


def test_a_length_in_kanji_is_read() -> None:
    assert read_plan_question("三ヶ月延長") == PlanQuestion(T.RENEW, 3)


def test_two_cases_of_one_topic_are_both_answered() -> None:
    assert read_plan_question("bisa bayar pakai gopay dari luar negeri?") == PlanQuestion(
        T.HOW_TO_PAY, None, ("methods", "abroad")
    )


def test_three_cases_of_one_topic_get_the_general_answer() -> None:
    text = "bayar pakai gopay dari luar negeri, keterangan transfer diisi apa"
    assert read_plan_question(text) == PlanQuestion(T.HOW_TO_PAY, None)


def test_two_topics_are_two_questions() -> None:
    assert read_plan_message("harga paket berapa, cara bayarnya gimana") == PlanMessage(
        (PlanQuestion(T.PRICE, None), PlanQuestion(T.HOW_TO_PAY, None))
    )
    assert read_plan_question("harga paket berapa, cara bayarnya gimana") is None


def test_three_topics_get_the_menu() -> None:
    assert read_plan_message("harga paket berapa, cara bayarnya, aktifnya kapan") == MENU


@pytest.mark.parametrize(
    "text", ["paket pribadi gimana ya kak bingung", "langganan yosan tuh worth gak sih wkwk"]
)
def test_a_clear_name_among_unknown_words_gets_the_menu(text: str) -> None:
    assert read_plan_message(text) == MENU


@pytest.mark.parametrize(
    "text",
    [
        "paket saya belum sampai kurir",
        "langganan netflix",
        "paket data",
        "perpanjang stnk",
        "harga emas",
        "daftar pengeluaran",
        "biaya admin bank",
        "kuota habis",
        "transfer ke mama",
    ],
)
def test_a_plain_plan_word_among_unknown_words_is_not_a_plan_message(text: str) -> None:
    assert read_plan_message(text) is None


@pytest.mark.parametrize(
    "text", ["extend my current plan", "今のプランを延長したい", "perpanjang paket saya sekarang"]
)
def test_the_current_plan_named_beside_renewing_is_renewing(text: str) -> None:
    question = read_plan_question(text)
    assert question is not None
    assert question.topic is T.RENEW


@pytest.mark.parametrize("text", ["my current plan", "今のプラン"])
def test_the_current_plan_named_alone_gets_the_menu(text: str) -> None:
    assert read_plan_message(text) == MENU


@pytest.mark.parametrize("text", ["what is my current plan", "今のプランは何"])
def test_asking_what_the_current_plan_is_is_the_status(text: str) -> None:
    question = read_plan_question(text)
    assert question is not None
    assert question.topic is T.STATUS
