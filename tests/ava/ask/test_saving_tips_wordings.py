"""Saving tips asked with words around the ask (D156, fix 5): why they ask, how they feel
about their spending, who they are, politeness. Those change nothing, so the tips come. A goal,
an amount, another period, another question or a subject that isn't money still sends the
message to the model. Every message is made up."""

import pytest

from ava.ask.router import route_question
from ava.ask.saving_tips import asks_for_saving_tips, asks_for_saving_tips_beside_an_amount
from ava.metadata.vocabulary import Route

ASKS_WITH_WORDS_AROUND = [
    "kak, gimana biar hemat?",
    "min tolong kasih tips hemat dong",
    "halo, aku mau nanya gimana caranya biar ga boros",
    "permisi, ada saran biar lebih hemat ga?",
    "tolong bantu aku biar hemat ya",
    "makasih sebelumnya, gimana biar irit?",
    "kasih tips ngirit ya kak",
    "bang, saranin cara hemat dong",
    "aku boros banget, gimana biar hemat",
    "aku ngerasa boros, harus kurangin apa ya",
    "pengeluaranku kebanyakan, gimana cara ngurangin",
    "kayaknya aku kebanyakan jajan, gimana biar hemat",
    "pusing deh, gimana biar hemat",
    "bingung harus kurangin pengeluaran apa",
    "aku capek boros terus, gimana biar hemat",
    "aku sadar aku boros, harus mulai hemat dari mana",
    "jujur aku boros parah, tips hemat dong",
    "gaji selalu habis, gimana biar hemat",
    "uang aku cepet banget habis, ada tips hemat?",
    "akhir bulan selalu bokek, gimana biar irit",
    "soalnya tiap bulan boncos, aku harus kurangin apa",
    "tiap bulan selalu kurang, gimana biar ga boros",
    "gajian cepet abis, saran biar hemat dong",
    "aku mahasiswa, gimana biar hemat",
    "aku anak kos, tips ngirit dong",
    "sebagai ibu rumah tangga, gimana caranya hemat",
    "aku baru kerja, gimana biar ga boros",
    "aku freelancer, saran biar hemat apa ya",
    "kasih tips ngirit ya, aku karyawan",
    "aku ibu dua anak, gimana biar hemat",
    "aku pengen lebih hemat, gimana caranya",
    "aku mau mulai hemat, ada saran?",
    "pengen berhenti boros, gimana ya",
    "gimana sih biar ga boros terus",
    "tips biar ga boros apa aja kak",
    "apa yang bisa aku kurangin biar hemat",
    "aku sebaiknya ngurangin pengeluaran apa",
    "bantu aku hemat dong",
    "gmn cara hemat",
    "gmn biar irit",
    "saranin cara ngirit dong",
    "gimana ngatur pengeluaran biar hemat",
    "aku harus hemat di mana",
    "pengeluaran mana yang bisa dipangkas",
    "mending kurangin apa dulu ya",
    "aku pengen nabung lebih banyak, gimana caranya",
    "biar bisa nabung lebih, aku harus kurangin apa",
    "gimana caranya biar aku lebih hemat bulan ini",
    "tips hemat buat aku dong",
    "hemat itu gimana caranya ya",
    "please give me tips to save money",
    "hi, how can i spend less?",
    "i'm a student, how can i save more",
    "i spend too much, what should i cut",
    "i feel like i overspend, any tips to save",
    "my salary is always gone, how do i save money",
    "thanks! what should i cut back on first",
    "could you give me some saving tips",
    "how do i stop overspending",
    "what can i cut to save money",
    "any advice on how to spend less",
    "help me save money please",
    "i'm broke every month, how can i save",
    "hello, tips to save money?",
]

KEPT_FOR_THE_MODEL = [
    # in the clause before the ask, where any other word may stand
    "aku mau nikah tahun depan, gimana biar hemat",
    "gaji aku 5jt, gimana biar hemat",
    "berapa pengeluaranku, gimana biar hemat",
    "pengen beli mobil, tips hemat dong",
    "gimana biar hemat 500rb sebulan",
    "gimana biar bisa nabung buat beli rumah",
    "tips hemat buat nikah tahun depan",
    "gimana biar hemat minggu depan",
    "gimana biar hemat tahun ini",
    "tips hemat kuota",
    "cara hemat listrik di rumah",
    "gimana biar hemat bensin",
    "tips hemat waktu",
    "aku mahasiswa, gimana biar lulus cepat",
    "kak, gimana cara transfer",
    "how can i save this photo",
    "how do i save battery",
    "what should i buy",
    "aku boros banget",
    "makasih ya",
    "gimana biar hemat, terus investasi apa yang bagus",
    "aku boros banget ya bulan ini?",
    "tips hemat baterai hp dong kak",
    "aku mahasiswa, tips hemat kuota dong",
    "how can i save my game",
    "what should i cut first, the cake or the bread",
    "gimana biar hemat air",
    "tips hemat bensin motor",
    "aku mau hemat, catat kopi 20rb",
    "apa yang harus aku kurangi dari makanan biar sehat",
]


@pytest.mark.parametrize("message", ASKS_WITH_WORDS_AROUND)
def test_words_around_the_ask_still_get_the_tips(message: str) -> None:
    assert route_question(message, False, ()).route == Route.SAVING_TIPS


@pytest.mark.parametrize("message", KEPT_FOR_THE_MODEL)
def test_a_goal_an_amount_a_period_or_another_subject_is_never_given_tips(message: str) -> None:
    assert not asks_for_saving_tips(message)


def test_a_money_choice_before_the_ask_goes_to_the_model_not_a_refusal() -> None:
    message = "mending jual emas, terus gimana biar hemat"
    assert asks_for_saving_tips(message)  # the reader alone would give tips
    # Neither tips nor the advice line: "hemat" makes the refusal unsure (bug 229).
    assert route_question(message, False, ()).route == Route.AGENT


@pytest.mark.parametrize("message", ["gimana biar hemat 500rb", "how can i save 500k a month"])
def test_the_tips_ask_beside_an_amount_is_read_once_the_amount_is_out(message: str) -> None:
    assert asks_for_saving_tips_beside_an_amount(message)
    assert not asks_for_saving_tips(message)  # the amount is the model's to answer


@pytest.mark.parametrize("message", ["beli buku tips hemat 80rb", "gimana biar hemat", "kopi 25rb"])
def test_an_entry_or_an_ask_with_no_amount_is_no_tips_ask_beside_an_amount(message: str) -> None:
    assert not asks_for_saving_tips_beside_an_amount(message)


@pytest.mark.parametrize(
    "message", ["pengeluaran mana yang harus dipotong", "how do i cut my spending"]
)
def test_asking_what_spending_to_cut_is_a_tips_ask(message: str) -> None:
    assert asks_for_saving_tips(message)
