"""Questions read from two parts said in any order (plan_question_parts.py): who is writing
with a doubt asks whether the account is Yosan's own, and the contact number with why or
shared asks why it is needed. The words come from parts.txt, so a new word is tested as
soon as it is added. Every message is made up."""

from itertools import product

import pytest

from ava.parsing.plan_question_lexicon import word_lines
from ava.parsing.plan_questions import PlanTopic, read_plan_message

T = PlanTopic
SMALL_WORDS = ["", "ini", "ya", "ga"]
LANGUAGES = ["id", "en"]
# Whether the account is real, or (with "fake yosan") a fake one asking for money: both
# answers say Yosan's own number never writes first.
SAFETY_CASES = {(T.SAFETY, "real_account"), (T.SAFETY, "money_request")}
# Entries that hold a part with an amount or a purchase: each must stay an entry.
ENTRY_FRAMES = ["{word} 25rb", "beli {word} 50rb", "bayar {word} 2500", "{word} baru 100rb"]


def parts_of(language: str) -> dict[str, list[str]]:
    """Each part's words in `language`'s parts.txt, under its "[part]" header."""
    parts: dict[str, list[str]] = {}
    current = ""
    for line in word_lines(language, "parts"):
        if line.startswith("["):
            current = line.strip("[]")
            parts[current] = []
        else:
            parts[current].append(line)
    return parts


def paired(first: list[str], second: list[str]) -> list[str]:
    """Every word of `first` with every word of `second`, either way round, with a small word."""
    messages: dict[str, None] = {}
    for one, other, small in product(first, second, SMALL_WORDS):
        for words in ([one, other, small], [small, other, one]):
            messages[" ".join(word for word in words if word) + "?"] = None
    return list(messages)


def cases_read(message: str) -> list[tuple[PlanTopic, str | None]]:
    read = read_plan_message(message)
    if read is None:
        return []
    return [(question.topic, detail) for question in read.questions for detail in question.details]


@pytest.mark.parametrize("language", LANGUAGES)
def test_who_with_a_doubt_asks_whether_the_account_is_real(language: str) -> None:
    parts = parts_of(language)
    messages = paired(parts["who"], parts["doubt"]) + paired(parts["number"], parts["doubt"])
    missed = [text for text in messages if not SAFETY_CASES & set(cases_read(text))]
    assert missed == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_number_with_why_or_shared_asks_why_it_is_needed(language: str) -> None:
    parts = parts_of(language)
    messages = paired(parts["number"], parts["why"] + parts["shared"])
    missed = [text for text in messages if (T.SIGN_UP, "why_email") not in cases_read(text)]
    assert missed == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_part_alone_in_an_entry_stays_an_entry(language: str) -> None:
    words = [word for part_words in parts_of(language).values() for word in part_words]
    entries = [frame.format(word=word) for word, frame in product(words, ENTRY_FRAMES)]
    read_as_plan = [text for text in entries + words if read_plan_message(text) is not None]
    assert read_as_plan == []


@pytest.mark.parametrize(
    "message",
    [
        "pulsa admin 2rb",
        "biaya admin 2500",
        "admin bank 6500",
        "nomor hp baru 25rb",
        "kamu bener ya",
    ],
)
def test_everyday_words_with_a_part_are_not_a_plan_question(message: str) -> None:
    assert read_plan_message(message) is None


@pytest.mark.parametrize(
    ("message", "topic", "detail"),
    [
        ("siapa yg lihat bukti", T.PROOF, "who_sees"),
        ("siapa yang lihat nomorku", T.SIGN_UP, "why_email"),
        ("lagi ada promo ga min", T.PROMO, "code"),
        ("perpanjang min", T.RENEW, None),
        ("paket ini asli?", T.SAFETY, None),
    ],
)
def test_a_part_beside_other_words_keeps_their_reading(
    message: str, topic: PlanTopic, detail: str | None
) -> None:
    read = read_plan_message(message)
    assert read is not None
    assert read.questions[0].topic == topic
    assert (detail in read.questions[0].details) if detail else read.questions[0].details == ()
