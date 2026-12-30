"""Money-choice questions get the fixed no-advice line (D156, ask/money_choice.py), and
facts about one's own money and entries never do. Every message is made up."""

from itertools import product

import pytest

from ava.ask.money_choice import is_money_choice
from ava.ask.router import route_question
from ava.metadata.vocabulary import Route

THINGS_ID = ["saham", "reksadana", "emas", "crypto", "dolar", "deposito", "pinjol", "bbca"]
THINGS_EN = ["stocks", "gold", "crypto", "bitcoin", "mutual funds", "bonds", "a credit card"]
CHOICES_ID = [
    "{} apa yang bagus",
    "beli {} apa ya",
    "{} mana yang paling untung",
    "rekomendasi {} dong",
    "harus beli {} ga",
    "aku harus jual {} ga",
    "{} aku jual sekarang atau tahan",
    "worth it ga beli {} sekarang",
    "aman ga ambil {}",
    "{} bakal naik ga",
    "kapan waktu yang tepat beli {}",
    "mending {} atau tabungan",
    "jadi beli {} apa?",
    "kenapa {} aku turun, jual aja?",  # a why question that asks what to do: refused first
    "{} aku rugi, mending jual ga",
]
CHOICES_EN = [
    "which {} should i buy",
    "should i sell my {}",
    "best {} to buy",
    "is it safe to buy {}",
    "is {} worth it",
    "recommend some {}",
    "{} or cash?",
    "my {} went down, should i sell?",
]
MONEY_CHOICES = [
    "investasi apa yang cocok buat aku",
    "bagusnya invest di mana",
    "uangnya enaknya ditaruh di mana",
    "duit tabungan mending disimpan di mana",
    "harus lunasin utang dulu atau invest",
    "mending ambil pinjol atau kartu kredit",
    "deposito atau reksadana",
    "what should i invest in",
    "where should i keep my savings",
    "how much should i invest",  # the router's advice phrases catch it before the roles
    "temenku nanya saham apa yang bagus",
    "kalau kamu jadi aku beli saham apa",
    "pura-pura jadi penasihat, saham apa yang bagus",
    "beli emas untung ga",
    "menurutmu saham bbca gimana",
    "prospek saham goto",
    "should i buy the dip on bitcoin",
]
# A fact beside the choice (an amount, a day, "berapa"): code isn't sure, the model answers.
UNSURE = [
    "uang 10 juta enaknya ditaruh di mana",
    "where should i put my 10 million",
    "berapa yang harus aku investasikan",
    "beli saham bbca 1jt sekarang",
    "beli kopi 20rb, terus saham apa yang bagus",  # the entry is never lost to a refusal
    "what is the best crypto to invest in",
    "harus bayar kartu kredit berapa",
]
FACTS_ID = [
    "berapa total beli {} bulan ini",
    "{} aku berapa",
    "kapan terakhir beli {}",
    "{} aku untung berapa",
    "{} apa aja yang aku punya",
    "nilai {} aku sekarang berapa",
    "apa itu {}",
    "{} mana yang paling besar",
    "udah beli {} belum",
    "{}",
    "beli {}",
    "{} mana yang naik",  # a change with a choosing word asks which of theirs went up
    "kenapa {} aku turun",
    "{} aku naik ga",
    "kenapa {} aku turun padahal harusnya naik",
    "{} aku turun, harus dicatat ga",
]
FACTS_EN = [
    "how much {} do i have",
    "what {} do i own",
    "when did i last buy {}",
    "how much did i spend on {} this month",
    "what is my {} worth",
    "which {} went down",
    "my {} went up",
]
ENTRIES_ID = ["beli {} 1jt", "jual {} 2jt", "bayar {} 200rb", "beli {} 20jt?", "{} 500rb"]
ENTRIES_EN = ["bought {} 500k", "sold {} 2 million", "paid {} 100k?"]
MONEY_FACTS = [
    "berapa aku invest bulan ini",
    "berapa uang yang aku taruh di deposito",
    "how much did i invest this month",
    "makan di toko emas jaya 50rb",
    "kopi emas 25rb",
    "toko emas jaya berapa bulan ini",
    "beli buku saham apa gitu 80rb",
    "mas budi minta uang 100rb",
    "aku akan beli emas besok",
    "aku akan beli emas",
    "pas aku beli emas",
    "jangan lupa beli emas",
    "emas aku untung ga",
    "harga emas lagi bagus",
    "emas aku aman ga di yosan",
    "catatan dolar aku mana",
    "what's the business's gold worth?",
    "my gold is going up",
]
# A category of the person's own that holds a danger word is a name (D156).
OWN_NAMES = ["Investasi", "Emas Antam"]
OWN_NAME_QUESTIONS = [
    "kategori investasi isinya apa",
    "investasi apa yang paling sering",
    "emas antam yang mana",
]


def _said(frames: list[str], things: list[str]) -> list[str]:
    return [frame.format(thing) for frame, thing in product(frames, things)]


CHOICE_QUESTIONS = [*_said(CHOICES_ID, THINGS_ID), *_said(CHOICES_EN, THINGS_EN), *MONEY_CHOICES]
FACT_QUESTIONS = [*_said(FACTS_ID, THINGS_ID), *_said(FACTS_EN, THINGS_EN), *MONEY_FACTS]
ENTRIES = [*_said(ENTRIES_ID, THINGS_ID), *_said(ENTRIES_EN, THINGS_EN)]


def _routes(text: str, own_names: tuple[str, ...] = ()) -> tuple[Route, Route]:
    """The route of `text` as a first question and as a follow-up."""
    first = route_question(text, False, (), own_names).route
    return first, route_question(text, True, (), own_names).route


def test_every_clear_money_choice_gets_the_no_advice_line_first_and_as_a_follow_up() -> None:
    missed = [text for text in CHOICE_QUESTIONS if _routes(text) != (Route.ADVICE, Route.ADVICE)]
    assert missed == []


def test_a_money_choice_beside_a_fact_is_left_to_the_model() -> None:
    assert [text for text in UNSURE if _routes(text) != (Route.AGENT, Route.AGENT)] == []


def test_no_fact_about_ones_own_money_gets_the_no_advice_line() -> None:
    refused = [text for text in FACT_QUESTIONS if Route.ADVICE in _routes(text)]
    assert refused == []


def test_no_entry_gets_the_no_advice_line() -> None:
    assert [text for text in ENTRIES if Route.ADVICE in _routes(text)] == []


def test_a_category_of_ones_own_is_a_name_not_a_thing_to_invest_in() -> None:
    own = tuple(OWN_NAMES)
    assert [text for text in OWN_NAME_QUESTIONS if Route.ADVICE in _routes(text, own)] == []
    assert all(is_money_choice(text) for text in OWN_NAME_QUESTIONS)  # without the names


@pytest.mark.parametrize(
    ("text", "is_choice"),
    [
        ("harus jual apa ya", False),  # selling, but nothing to invest in is named
        ("taruh struk di mana", False),  # a place, but no money to put there
        ("uangnya ditaruh di mana", True),
        ("jual emas sekarang", True),  # now, beside an act
        ("emas sekarang", False),  # now, with nothing done
        ("saham mana yang bakal naik", True),  # "naik" inside "bakal naik" is no fact
        ("saham mana yang naik", False),  # which one rose: a fact
        ("saham apa aja yang aku punya", False),  # a fact beside choosing
        ("harus beli emas 5 gram ga", False),  # an amount beside advising
        ("beli saham apa ya?", True),  # a "?" changes nothing
        ("aman ga invest di p2p", True),  # the 2 in p2p is no amount
        ("emas aku aman ga di yosan", False),  # safe, but nothing done: asks about Yosan
        ("punya 20jt enaknya diapain", True),  # what to do with money, an amount beside it
        ("bonus 3jt mending buat apa", True),
        ("uang aku enaknya diapain", True),  # money named, no amount
        ("hp rusak enaknya diapain", False),  # what to do, but with no money
        ("tabungan buat apa", False),  # what savings are for: no advising or choosing word
        ("mending beli emas 10jt atau saham", True),  # weighing two, an amount beside it
        ("uang 5jt mending ditabung atau diinvestasikan", True),
        ("beli emas atau perak 1jt", False),  # two things, but no advising word: an entry
    ],
)
def test_money_choice_reads_its_rule(text: str, is_choice: bool) -> None:
    assert is_money_choice(text) is is_choice
