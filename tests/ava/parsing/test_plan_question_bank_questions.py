"""The word bank for plan questions (D147): prices, status, paying, payment checks, codes and
money back, as people type them in a chat in Indonesian, English and Japanese. Every
sentence here is made up.

A length is read only where one fits (a price); the other questions take none."""

import pytest

from ava.parsing.plan_questions import PlanQuestion, PlanTopic, read_plan_question

PRICE: list[tuple[str, int | None]] = [
    # Indonesian
    ("harga langganan pribadi berapa", None),
    ("brp harga paket setahun", 12),
    ("paketnya berapa kak", None),
    ("brp paket pribadi sebulan", 1),
    ("berapa harga per bulan", None),
    ("pribadi berapa min", None),
    ("bayar berapa ya kalo 6 bulan", 6),
    ("tarif langganan gimana", None),
    ("info harga paket dong", None),
    ("hrg paket 3 bulan", 3),
    ("harga nya brp", None),
    ("berapaan sih langganannya", None),
    ("biaya paket per tahun", None),
    # English
    ("how much is pribadi for a year", 12),
    ("what's the price of the plan", None),
    ("how much's the plan", None),
    ("how much does it cost", None),
    ("price list pls", None),
    ("monthly fee for pribadi", None),
    ("how much for 6 months", 6),
    ("pricing", None),
    ("what does the subscription cost", None),
    ("how much per month", None),
    # Japanese
    ("プランの料金はいくらですか", None),
    ("年額はいくら", None),
    ("プランはいくら", None),
    ("サブスクっていくら", None),
    ("1年プランの値段", 12),
    ("月額を教えてください", None),
    ("pribadiの料金", None),
    ("3ヶ月の料金はおいくらですか", 3),
]

STATUS: list[str] = [
    # Indonesian
    "paket saya sampai kapan",
    "sampe kapan paket aku",
    "masa aktif paket saya kapan habis",
    "berapa hari lagi paket ku",
    "masih aktif gak langganan saya",
    "paket aku apa ya",
    "pakai paket apa saya sekarang",
    "status langganan saya",
    "kapan berakhir langganan pribadi",
    "langganannya kadaluarsa kapan",
    "cek paket dong min",
    "masa berlaku paket gratis",
    "sisa berapa hari gratisan saya",
    # English
    "what plan am i on",
    "when does my plan expire",
    "how many days left on my plan",
    "my current plan",
    "is my subscription still active",
    "my plan is valid until when",
    "has my plan expired",
    "expiry date of my plan",
    "status",
    # Japanese
    "今のプランは何ですか",
    "残り日数を教えて",
    "いつまで有効ですか",
    "プランの有効期限",
    "プランはいつ終わる",
    "サブスクの期限切れはいつ",
    "残り何日ですか",
]

HOW_TO_PAY: list[str] = [
    # Indonesian
    "cara bayar paket pribadi gimana",
    "bayar ke mana kak",
    "tf kemana gan",
    "bayarnya kemana sis",
    "transfer kmn min",
    "metode pembayaran apa aja",
    "bisa bayar pakai apa",
    "norek yosan dong",
    "rekening tujuan mana",
    "cara tf langganan",
    "mau bayar langganan",
    "bank apa kak",
    # English
    "how do i pay for pribadi",
    "what's your bank account",
    "what's your account number",
    "payment method",
    "how to transfer for my plan",
    "pay for my plan",
    # Japanese
    "支払い方法を教えてください",
    "どこに振込すればいいですか",
    "振込先を教えて",
    "プランの払い方",
    "口座番号を教えてください",
    "ヨサンの口座はどこ",
]

PAYMENT_CHECK: list[str] = [
    # Indonesian
    "udah tf ya kak",
    "saya sudah bayar",
    "udh tf kak blm dicek ya",
    "sdh bayar tp blm aktif",
    "pembayaranku udah masuk belum min",
    "kok paket saya belum aktif",
    "barusan transfer kak tolong dicek",
    "udah diterima belum pembayaran saya",
    "transfer saya sudah masuk belum",
    "status pembayaran saya",
    "kapan aktif paketnya",
    "udah kirim bukti kak",
    "bukti pembayaran sudah dicek belum",
    # English
    "i've paid for my plan",
    "did you get my payment",
    "i already paid",
    "has my payment gone through",
    "where's my payment",
    "my plan is not active yet",
    "i transferred already",
    # Japanese
    "振り込みました、確認してください",
    "支払いました",
    "入金確認をお願いします",
    "振込済みです",
    "届きましたか",
]

CODE: list[str] = [
    # Indonesian
    "kode paket saya apa",
    "kodenya apa ya",
    "isi berita transfer apa",
    "kode pembayaran",
    "lupa kode paket",
    "belum dapat kode kak",
    "kode transfernya apa",
    # English
    "what's my plan code",
    "transfer code",
    "what is the code",
    "my code for pribadi",
    # Japanese
    "コードを教えて",
    "プランコードは何ですか",
    "振込コードを教えてください",
]

MONEY_BACK: list[str] = [
    # Indonesian
    "minta refund paket",
    "refund dong",
    "uangnya kembali gak",
    "bisa refund paket pribadi",
    "kelebihan transfer kak",
    "pengembalian dana gimana",
    "refun kak",
    # English
    "can i get a refund",
    "i want my money back",
    "refund my payment please",
    "overpaid for my plan",
    "refund",
    # Japanese
    "返金してほしいです",
    "返金できますか",
    "二重払いです",
    "プランの返金",
]


@pytest.mark.parametrize(("text", "months"), PRICE)
def test_a_price_question_is_read_with_its_length(text: str, months: int | None) -> None:
    assert read_plan_question(text) == PlanQuestion(PlanTopic.PRICE, months)


@pytest.mark.parametrize("text", STATUS)
def test_asking_which_plan_and_until_when_is_read_as_status(text: str) -> None:
    assert read_plan_question(text) == PlanQuestion(PlanTopic.STATUS, None)


@pytest.mark.parametrize("text", HOW_TO_PAY)
def test_asking_how_or_where_to_pay_is_read_as_how_to_pay(text: str) -> None:
    assert read_plan_question(text) == PlanQuestion(PlanTopic.HOW_TO_PAY, None)


@pytest.mark.parametrize("text", PAYMENT_CHECK)
def test_asking_whether_a_payment_was_seen_is_read_as_payment_check(text: str) -> None:
    assert read_plan_question(text) == PlanQuestion(PlanTopic.PAYMENT_CHECK, None)


@pytest.mark.parametrize("text", CODE)
def test_asking_for_the_plan_code_is_read_as_code(text: str) -> None:
    assert read_plan_question(text) == PlanQuestion(PlanTopic.CODE, None)


@pytest.mark.parametrize("text", MONEY_BACK)
def test_asking_for_money_back_is_read_as_money_back(text: str) -> None:
    assert read_plan_question(text) == PlanQuestion(PlanTopic.MONEY_BACK, None)
