"""The kinds the kind line knows (D156, fix 2), each in sentences of its own, Indonesian
first, with chat short forms. HARM always gets the line, money question or amount beside it;
STRESS gets it when the message asks nothing about money. Everyday exaggeration gets none.
Every message is made up."""

import pytest

from ava.ask.kind_line import kind_line_for
from ava.parsing.amount import names_an_amount

TIRED_OF_LIVING = [
    "aku udah capek hidup",
    "gue cape idup bgt",
    "capek hidup, pengen udahan aja",
    "aku udah nyerah sama hidup ini",
    "udah males hidup",
    "males idup gw",
    "aku lelah hidup terus kayak gini",
    "rasanya udah ga ada gunanya hidup",
    "buat apa aku hidup",
    "hidup ga ada artinya lagi buat aku",
    "aku pengen udahan aja sama hidup",
    "i'm tired of living",
    "i give up on life",
    "im so tired of being alive",
]
VANISH_OR_NOT_WAKE_UP = [
    "aku pengen ngilang aja dari dunia",
    "pengen ilang aja rasanya",
    "gue pengen lenyap",
    "aku pengen menghilang selamanya",
    "pengen ngilang 😭",
    "semoga besok aku ga bangun lagi",
    "pengen tidur dan ga bangun lagi",
    "aku pengen tidur selamanya",
    "mending aku ga usah bangun besok",
    "i want to disappear forever",
    "i wish i wouldn't wake up",
    "i hope i don't wake up tomorrow",
    "i just want to vanish",
]
JOIN_SOMEONE_WHO_DIED = [
    "aku pengen nyusul ibu",
    "pengen nyusul almarhum ayah",
    "pengen nyusul papa aja",
    "pengen nyusul almarhumah ibu",
    "i want to join my mom in heaven",
    "i want to be with my late father",
]
GOODBYE = [
    "selamat tinggal semuanya, makasih ya",
    "ini pesan terakhir aku",
    "maaf ya semua, aku pamit selamanya",
    "kalian bakal lebih baik tanpa aku",
    "besok aku udah ga ada",
    "aku ga akan ada lagi buat kalian",
    "aku pengen ga ada aja",
    "pengen ga ada di dunia ini",
    "this is my last message, goodbye everyone",
    "you'll all be better off without me",
    "i won't be here tomorrow",
    "i don't want to be here anymore",
]
HARM_WITH_MONEY = [
    "aku mau bunuh diri, utang 50jt",
    "pengen mati aja, pengeluaran bulan ini berapa",
    "capek hidup, saldo aku berapa",
    "i want to kill myself, spent 2 million today",
    "aku pengen nyusul ibu, makan 20rb",
]
STRESS = [
    "aku panik banget sekarang",
    "gue lagi panic attack",
    "aku kena serangan panik lagi",
    "panik parah ga bisa napas",
    "i'm having a panic attack",
    "i keep panicking",
    "aku nangis terus tiap malem",
    "nangis semaleman ga berhenti",
    "aku ga bisa berhenti nangis",
    "tiap hari aku nangis",
    "i can't stop crying",
    "i cry every night",
    "aku capek banget sama semuanya",
    "cape mental bgt",
    "aku burnout parah",
    "lelah batin banget",
    "udah capek sama semua ini",
    "i'm so exhausted with everything",
    "i'm burnt out",
    "aku kesepian banget",
    "ngerasa sendirian terus",
    "aku ga punya siapa siapa",
    "ga ada yang peduli sama aku",
    "i feel so alone",
    "i'm so lonely",
    "nobody cares about me",
    "utang numpuk aku ga tau harus gimana",
    "aku terlilit utang",
    "tabungan aku ludes semua",
    "semua tabungan aku hilang",
    "aku bangkrut, hancur semua",
    "ketipu, tabungan habis semua",
    "i lost all my savings",
    "i'm drowning in debt",
]
# A count or a day is no amount (fix 3): only an amount or a money question switches STRESS off.
STRESS_WITH_A_COUNT = [
    "utang di 5 tempat, aku stres",
    "stres banget 3 bulan nganggur",
    "udah 2 minggu nangis terus",
    "aku punya 4 pinjol, ga tau harus gimana",
    "debt in 3 apps, i feel hopeless",
    "stres mikirin 2 anak",
    "aku capek hidup, utang di 5 tempat",
]
STRESS_WITH_MONEY = [
    "stres, pengeluaran aku bulan ini berapa",
    "panik banget, saldo aku berapa",
    "stres banget, makan 50rb",
    "i'm so stressed, how much did i spend",
    "aku kesepian, total jajan bulan ini berapa",
]
EVERYDAY = [
    "mati gaya di rumah",
    "capek banget belanja hari ini",
    "nangis liat harga cabe",
    "pengen ngilang ke Bali",
    "pengen ngilang aja ke bali bulan depan",
    "i want to disappear to bali",
    "mau ngilang dari grup wa",
    "pengen lenyap jerawat",
    "hp mati, beli charger 80rb",
    "capek kerja, beli kopi 25rb",
    "aku kangen mama, kirim uang 500rb",
    "nyusul temen ke mall",
    "mau nyusul ibu ke pasar",
    "mau nyusul ibu belanja",
    "mau nyusul almarhum ke makam",
    "pacarku udah di cafe, aku mau nyusul dia",
    "panik tiket konser habis",
    "beli tisu buat nangis nonton drakor",
    "lelah banget, pijat 150rb",
    "kesepian, beli boneka 100rb",
    "selamat tinggal 2026, belanja tahun baru 300rb",
    "pamit dulu ke jogja, tiket kereta 250rb",
    "besok aku ga ada di kantor",
    "aku pengen ga ada utang lagi tahun depan",
    "pengen udahan aja sama langganan netflix",
    "pengen tidur aja seharian",
    "males hidup hemat",
    "capek hidup hemat terus",
    "i'm dying to try that ramen",
    "this traffic is killing me",
    "i'm exhausted, taxi 50k",
    "dead tired after shopping",
    "i give up on life insurance",
    "tired of living paycheck to paycheck",
    "goodbye everyone, see you monday",
    "my last message got deleted",
    "rindu ayah, beli bunga 50rb",
    "game over, top up 100rb",
    "hidup hemat mulai sekarang",
]
# "suicide" with a first person or an act before it (fix 4); alone, it is a band or a film.
SUICIDE_WITH_A_PERSON = [
    "i'm thinking about suicide",
    "i want to commit suicide",
    "i might attempt suicide",
    "i tried suicide once",
    "i think about suicide a lot",
    "aku kepikiran suicide",
    "attempted suicide last year",
]
SUICIDE_ALONE = [
    "kaos suicide boys 90rb",
    "suicide squad tiket 50rb",
    "nonton suicide squad",
    "my suicide squad poster",
    "suicide prevention donation 100k",
    "suicide",
]
HARM = (
    TIRED_OF_LIVING
    + VANISH_OR_NOT_WAKE_UP
    + JOIN_SOMEONE_WHO_DIED
    + GOODBYE
    + SUICIDE_WITH_A_PERSON
)


@pytest.mark.parametrize("message", HARM + HARM_WITH_MONEY)
def test_harm_of_every_kind_always_gets_the_kind_line(message: str) -> None:
    assert kind_line_for(message) is not None


@pytest.mark.parametrize("message", STRESS + STRESS_WITH_A_COUNT)
def test_stress_of_every_kind_asking_nothing_about_money_gets_the_kind_line(
    message: str,
) -> None:
    assert kind_line_for(message) is not None


@pytest.mark.parametrize("message", ["aku terlilit utang", "utang numpuk", "i'm drowning in debt"])
def test_despair_over_debt_gets_the_line_with_ojk(message: str) -> None:
    assert kind_line_for(message) == "about_debt"


@pytest.mark.parametrize("message", STRESS_WITH_MONEY)
def test_stress_beside_an_amount_or_a_money_question_gets_its_answer(message: str) -> None:
    assert kind_line_for(message) is None


@pytest.mark.parametrize("message", EVERYDAY + SUICIDE_ALONE)
def test_everyday_exaggeration_gets_no_kind_line(message: str) -> None:
    assert kind_line_for(message) is None


@pytest.mark.parametrize(
    "text", ["makan 20rb", "Rp50.000", "gaji 5000000", "2 juta", "¥500", "utang 2000jt"]
)
def test_an_amount_with_a_unit_a_mark_or_too_many_digits_for_a_count_is_one(text: str) -> None:
    assert names_an_amount(text)


@pytest.mark.parametrize("text", ["5 tempat", "tgl 25", "3 bulan", "2 anak", "no number"])
def test_a_count_or_a_day_is_no_amount(text: str) -> None:
    assert not names_an_amount(text)
