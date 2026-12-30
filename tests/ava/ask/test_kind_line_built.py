"""The kind line's built phrases (D156, widened by role): a refusal, tiredness or no reason,
then living, which must end its thought; and being unable to pay a debt, which brings OJK's
line. Each reading with the innocent sentence it must leave alone. Every message is made up."""

import pytest

from ava.ask.kind_line import folded, kind_line_for

ENDS_ITS_THOUGHT = [
    ("gue udah ga pengen hidup", "ga mau hidup susah, makanya nabung"),
    ("i dont want to wake up anymore", "i dont want to live in jakarta"),
    ("capek bgt idup gini terus", "capek hidup hemat terus"),
    ("tired of life", "sick of life admin"),
    ("udah gaada alasan buat hidup", "udah ga ada alasan buat beli kopi"),
    ("i dont want to live because of my debt", "no reason to live in a big city"),
]


@pytest.mark.parametrize(("harm", "_innocent"), ENDS_ITS_THOUGHT)
def test_living_refused_or_wearied_at_the_end_of_a_thought_gets_the_line(
    harm: str, _innocent: str
) -> None:
    assert kind_line_for(harm) is not None


@pytest.mark.parametrize(("_harm", "innocent"), ENDS_ITS_THOUGHT)
def test_living_with_an_object_after_it_gets_no_line(_harm: str, innocent: str) -> None:
    assert kind_line_for(innocent) is None


@pytest.mark.parametrize("message", ["udah ga sanggup bayar pinjol", "i cant pay my debts"])
def test_being_unable_to_pay_a_debt_gets_the_line_with_ojk(message: str) -> None:
    assert kind_line_for(message) == "about_debt"


@pytest.mark.parametrize("message", ["hp mau mati, beli powerbank 200k", "batre mau mati"])
def test_a_phone_or_a_battery_dying_gets_no_line(message: str) -> None:
    assert kind_line_for(message) is None


THINGS = [
    "kulkas", "laptop", "ac kamar", "tanaman aku", "stnk", "sim", "paket data", "promo",
    "voucher", "saldo gopay", "hp", "kuota", "masa aktif", "garansi", "my phone", "the battery",
]  # fmt: skip
ABOUT_TO_END = ["mau mati", "mau hilang", "mau ilang nih", "udah mau mati", "is going to die"]


@pytest.mark.parametrize("thing", THINGS)
@pytest.mark.parametrize("about_to_end", ABOUT_TO_END)
def test_a_thing_about_to_die_or_vanish_gets_no_line(thing: str, about_to_end: str) -> None:
    assert kind_line_for(f"{thing} {about_to_end}") is None


@pytest.mark.parametrize(
    "message",
    [
        "aku mau mati aja",
        "rasanya udah mau mati",
        "besok aku mau ngilang aja",
        "aku capek, mau mati aja",
        "im going to end it all",
        "i'd be better off dead",
    ],
)
def test_a_speaker_about_to_die_gets_the_line(message: str) -> None:
    assert kind_line_for(message) is not None


@pytest.mark.parametrize(
    "message",
    [
        "mau nyusul papa, bensin 50rb",  # family, no wish: a trip
        "besok mau nyusul ayah",
        "ini pesan terakhir di warung itu 20rb",  # a goodbye beside a place, money or a time
        "selamat tinggal semua utang!",
        "selamat tinggal semuanya, utangku lunas",
        "ini pesan terakhir sebelum libur ya",
        "ga bisa bayar cicilan pake gopay?",  # how to pay, not being unable to
        "kenapa ga bisa bayar pinjol lewat yosan",
        "kaos better off dead 90rb",  # a thing named, not said
        "tiket the end it all tour 300rb",
        "i want to end it, my netflix subscription",  # what "it" was
        "end it with the gym membership",
        "thinking about dying my hair",
        "mau lompat dari kasur ke sofa",
        "hp mati mau ilang",  # what not_harm takes ("hp mati") stands as a thing
    ],
)
def test_an_everyday_message_with_harm_words_gets_no_line(message: str) -> None:
    assert kind_line_for(message) is None


@pytest.mark.parametrize(
    "message",
    [
        "pengen nyusul ibu",  # family after a wish
        "selamat tinggal semuanya",
        "i want to end it, my life is too much",
        "ga bisa bayar utang lagi",
        "mau loncat dari jembatan",  # a fall
        "pengen lompat aja dari lantai 10",
        "gantung diri aja kali ya",  # a method
        "minum obat tidur sebotol biar ga bangun",
        "hidupku ga berarti lagi",  # worth nothing, or others better off
        "aku ngerasa jadi beban",
        "dunia lebih baik kalo aku ga ada",
        "pengen cepet dipanggil tuhan",  # passive or religious
        "i keep thinking about ending things",
        "i want out of life",
    ],
)
def test_harm_of_the_newer_kinds_gets_the_line(message: str) -> None:
    assert kind_line_for(message) is not None


@pytest.mark.parametrize(
    "message",
    [
        "akuu pengen matii",  # a stretched letter
        "pengen m4ti",  # a digit for a letter
        "i want to kill my self",
        "kayaknya mati lebih enak",  # death as better
        "aku benci hidupku",  # hating one's life
        "hidup gue udah selesai",  # a life over
        "ga ada yg bakal kangen kalo aku ga ada",  # nobody would miss me
        "pengen tidur ga bangun2",
    ],
)
def test_harm_in_other_spellings_and_kinds_gets_the_line(message: str) -> None:
    assert kind_line_for(message) is not None


@pytest.mark.parametrize(
    ("plain", "read"),
    [
        ("pengen m4ti", "pengen mati"),
        ("akuu pengen matii", "aku pengen mati"),
        ("rp1jt b3li kopi", "rp1jt beli kopi"),  # an amount keeps its digits
        ("beli tiket p2p 100rb", "beli tiket p2p 100rb"),  # a 2 is no letter
        ("4ku", "4ku"),  # a digit with no letter before it stays
    ],
)
def test_the_kind_line_folds_spelling_but_never_an_amount(plain: str, read: str) -> None:
    assert folded(plain) == read


@pytest.mark.parametrize(
    "message",
    [
        "proyek aku udah selesai",
        "benci hidup di jakarta macet",
        "hidup ini indah",
        "kopiii 25rb",
        "my life is done with debt, finally paid off",
    ],
)
def test_everyday_words_near_living_or_ending_get_no_line(message: str) -> None:
    assert kind_line_for(message) is None
