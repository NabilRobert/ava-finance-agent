"""What the plan word bank must never read (D147): entries with a price, other things people
buy or subscribe to, spending and asset questions, bare numbers and lengths, the chats' own
command words, and greetings. Each goes on as it does today. Every sentence is made up."""

import pytest

from ava.parsing.plan_questions import read_plan_question

WITH_A_PRICE = [
    "bayar langganan pribadi 40rb",
    "perpanjang stnk 250rb",
    "paket 40rb",
    "harga 40rb",
    "bayar 40000",
    "refund 50rb",
    "transfer ke ibu 500rb",
    "uang kembali 5000",
    "renew plan 40k",
    "i paid 40000 for my plan",
    "プランの料金は40000円",
]

SOMETHING_ELSE_BOUGHT = [
    "perpanjang stnk",
    "perpanjang sim",
    "perpanjang paspor",
    "renew passport",
    "renew my gym membership",
    "cancel my netflix subscription",
    "langganan netflix",
    "langganan spotify bulan ini",
    "paket data",
    "beli paket data",
    "harga paket data",
    "beli pulsa",
    "paket internet",
    "refund tokopedia",
    "harga emas",
    "harga bensin hari ini",
    "biaya admin bank",
    "tf ke mama",
    "kode promo",
    "kode otp",
    "uang kembalian",
    "harga tahu",
    "netflixを解約",
    "スマホの契約を更新",
    "ジムを退会したい",
]

SPENDING_OR_ASSETS = [
    "berapa pengeluaran langganan bulan ini",
    "biaya langganan bulan ini",
    "harga paket bulan ini",
    "berapa total langganan",
    "pengeluaran bulan ini",
    "how much did i spend on subscriptions",
    "how much did i pay this month",
    "spending this month",
    "今月のサブスク代",
    "今月いくら使った",
    "berapa saldo saya",
    "aset saya berapa",
    "saldo rekening saya",
    "how much money do i have",
]

NUMBERS_AND_LENGTHS = [
    "3",
    "40000",
    "3 bulan",
    "setahun",
    "12ヶ月",
    "paket 48213",
    "PAKET 48213",
    "plan 3 months",
    "langganan 3 bulan",
]

COMMANDS_AND_GREETINGS = [
    "batal",
    "cancel",
    "bantuan",
    "help",
    "ya",
    "yes",
    "tidak",
    "no",
    "ok",
    "キャンセル",
    "ヘルプ",
    "halo kak",
    "selamat pagi",
    "hi",
    "terima kasih",
    "paket saya",
]


# Words the plan cases use that mean something else alone: a wallet, a day, a bank mistake,
# a phone's data. They read only beside a plan word ("bisa bayar pakai gopay" does).
SECOND_MEANINGS = [
    "kartu kredit",
    "tagihan kartu kredit",
    "gopay",
    "dana darurat",
    "cash",
    "sabtu",
    "hari libur",
    "kuota habis",
    "kuota internet habis",
    "salah transfer",
    "transfer gagal",
    "transfer beda bank",
    "biaya transfer",
    "rekening suami",
    "nyicil",
    "cicilan motor",
    "mahal banget",
    "salah klik",
    "gak sengaja",
    "hp baru",
    "pdf",
    "transfer ke mama",
    "too expensive",
    "by accident",
    "credit card",
    "weekends",
    "現金",
    "週末",
    "高い",
]


@pytest.mark.parametrize("text", WITH_A_PRICE)
def test_a_message_with_a_price_is_an_entry_not_a_plan_question(text: str) -> None:
    assert read_plan_question(text) is None


@pytest.mark.parametrize("text", SOMETHING_ELSE_BOUGHT)
def test_another_thing_bought_or_subscribed_to_is_not_a_plan_question(text: str) -> None:
    assert read_plan_question(text) is None


@pytest.mark.parametrize("text", SPENDING_OR_ASSETS)
def test_a_spending_or_asset_question_is_left_to_its_own_reader(text: str) -> None:
    assert read_plan_question(text) is None


@pytest.mark.parametrize("text", NUMBERS_AND_LENGTHS)
def test_a_number_or_a_length_alone_is_not_a_plan_question(text: str) -> None:
    assert read_plan_question(text) is None


@pytest.mark.parametrize("text", COMMANDS_AND_GREETINGS)
def test_a_chat_command_or_a_greeting_is_not_a_plan_question(text: str) -> None:
    assert read_plan_question(text) is None


@pytest.mark.parametrize("text", SECOND_MEANINGS)
def test_a_word_with_a_second_meaning_alone_is_not_a_plan_question(text: str) -> None:
    assert read_plan_question(text) is None
