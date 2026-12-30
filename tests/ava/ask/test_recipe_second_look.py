"""The second look (D155) on generated grids: a slip in any word of the reading grid's
questions is read as the clean question or left to the AI, never as anything else; a slip
in a word that changes the meaning always goes to the AI. The look runs as answer.py runs
it: only when the first look reads nothing, and a reading whose names the person never
noted is dropped, as choose() drops it."""

from collections.abc import Callable, Iterator
from itertools import product
from typing import Final

from ava.ask.plain_tokens import pieces_of
from ava.ask.recipes.answer import readings_of
from ava.ask.recipes.reading import Reading
from ava.ask.recipes.reading_words import SMALL_TALK, recipe_lexicon
from ava.ask.recipes.second_look import MEANING_ROLES, second_look
from ava.ask.recipes.spelling import is_one_slip

from .test_recipe_reading_grid import (
    ASKED,
    EN_ASKING,
    EN_PERIODS,
    EN_TURNED,
    ID_ASKING,
    ID_PERIODS,
    ID_TURNED,
    NAMES,
    SHOWN_FAILURES,
    grid_of,
)

OWN_WORDS: Final = frozenset(NAMES)  # the person has noted every grid name
SHORTEST_SLIPPED: Final = 4
# The look must read most slips, or the grid would pass with a look that reads nothing.
MOST_READ_RIGHT: Final = 0.5  # the second look leaves words of three letters or fewer alone

type Slip = Callable[[str], str]
SLIPS: Final[tuple[Slip, ...]] = (
    lambda word: word[0] + word[2] + word[1] + word[3:],  # two neighbours swapped
    lambda word: word[0] + word[2:],  # one letter missing
    lambda word: word[:2] + word[1] + word[2:],  # one letter twice
    lambda word: word[:-1] + ("a" if word[-1] != "a" else "e"),  # the last letter wrong
)


def _kept(readings: tuple[Reading, ...]) -> tuple[Reading, ...]:
    """As choose() keeps them: a reading whose names the person never noted is dropped."""
    return tuple(
        reading
        for reading in readings
        if not reading.names or any(name in OWN_WORDS for name in reading.names)
    )


def _final_readings(question: str) -> tuple[Reading, ...]:
    """What code would answer: the first look, else the second (answer.py runs it when the
    first leaves nothing kept)."""
    found = _kept(readings_of(question, ASKED, ()))
    if found:
        return found
    look = second_look(question, ASKED, OWN_WORDS)
    return () if look is None else _kept(readings_of(look.question, ASKED, ()))


def _slipped(question: str) -> Iterator[str]:
    """The question with one slip in one word, for every long enough word and every slip."""
    words = question.split(" ")
    for at, slip in product(range(len(words)), SLIPS):
        word = words[at]
        if len(word) >= SHORTEST_SLIPPED and word.isalpha():
            yield " ".join([*words[:at], slip(word), *words[at + 1 :]])


def _some_names(grid: Iterator[tuple[str, Reading]]) -> Iterator[tuple[str, Reading]]:
    """Every other grid name: each slip of every word is tried, so half the names keeps the
    grid's every shape at half the run time."""
    kept = NAMES[::2]
    return ((question, reading) for question, reading in grid if reading.names[0] in kept)


def _misread(grid: Iterator[tuple[str, Reading]]) -> tuple[int, int, list[str]]:
    """How many slipped questions, how many read right, and those read wrong."""
    count, right, failures = 0, 0, list[str]()
    for clean, expected in _some_names(grid):
        for question in _slipped(clean):
            count += 1
            found = _final_readings(question)
            if any(reading != expected for reading in found):
                failures.append(f"{question!r}: {found[:1]}")
            right += bool(found)
    return count, right, failures


def test_a_slip_in_any_indonesian_grid_word_is_read_right_or_left_to_the_ai() -> None:
    count, right, failures = _misread(grid_of(ID_ASKING, ID_PERIODS, ("",)))

    assert count > 2_000
    print(f"indonesian: {right} of {count} slipped questions read right")
    assert right > count * MOST_READ_RIGHT
    assert failures == [], failures[:SHOWN_FAILURES]


def test_a_slip_in_any_english_grid_word_is_read_right_or_left_to_the_ai() -> None:
    count, right, failures = _misread(grid_of(EN_ASKING, EN_PERIODS, ("",)))

    assert count > 1_000
    print(f"english: {right} of {count} slipped questions read right")
    assert right > count * MOST_READ_RIGHT
    assert failures == [], failures[:SHOWN_FAILURES]


def _meaning_words_slipped(turn: str) -> Iterator[str]:
    """The turn with one slip in one of its words that change the meaning ("selian" for
    "selain"); its other words ("bulan lalu") are slipped by the grids above."""
    lexicon = recipe_lexicon(())
    words = turn.split(" ")
    for at, slip in product(range(len(words)), SLIPS):
        token = lexicon.get(words[at])
        is_meaning = token is not None and token.role in MEANING_ROLES
        if is_meaning and len(words[at]) >= SHORTEST_SLIPPED:
            yield " ".join([*words[:at], slip(words[at]), *words[at + 1 :]])


def test_a_slip_in_a_word_that_changes_the_meaning_always_goes_to_the_ai() -> None:
    count, failures = 0, list[str]()
    for turns, grid in (
        (ID_TURNED, grid_of(ID_ASKING, ID_PERIODS, ("",))),
        (EN_TURNED, grid_of(EN_ASKING, EN_PERIODS, ("",))),
    ):
        for (question, _), turn in product(_some_names(grid), turns):
            for slipped in _meaning_words_slipped(turn):
                count += 1
                asked = slipped.format(question=question)
                if _final_readings(asked):
                    failures.append(repr(asked))
    assert count > 2_000
    assert failures == [], failures[:SHOWN_FAILURES]


def test_a_slip_is_corrected_and_said() -> None:
    look = second_look("brp kpoi bulan ini", ASKED, OWN_WORDS)

    assert look is not None
    assert look.question == "brp kopi bulan ini"
    assert look.corrected == (("kopi", "kpoi"),)


def test_a_word_one_slip_from_two_words_is_not_guessed() -> None:
    two_names = OWN_WORDS | {"kopa"}  # "kopu" is one slip from "kopi" and from "kopa"

    assert second_look("brp kopu bulan ini", ASKED, two_names) is None


def test_a_word_in_the_person_s_entries_is_never_corrected() -> None:
    with_kopiko = OWN_WORDS | {"kopiko"}

    look = second_look("btw brp kopiko bulan ini", ASKED, with_kopiko)

    assert look is not None and look.corrected == ()
    assert look.question == "brp kopiko bulan ini"


def test_small_talk_never_holds_a_word_with_a_meaning() -> None:
    lexicon = recipe_lexicon(())
    meaningful = [
        phrase
        for phrase in SMALL_TALK
        for piece in pieces_of(phrase, lexicon)
        if piece.role not in ("filler", "unknown", "break")
    ]

    assert meaningful == []


def test_one_slip_is_one_letter_wrong_missing_extra_or_swapped() -> None:
    assert [is_one_slip(written, "kopi") for written in ("kopa", "kop", "kopii", "kpoi")] == [
        True
    ] * 4
    assert [is_one_slip(written, "kopi") for written in ("kopi", "kapa", "ko", "ipok")] == [
        False
    ] * 4


def test_a_word_of_three_letters_is_never_guessed() -> None:
    assert second_look("brp grb bulan ini", ASKED, OWN_WORDS) is None  # only "grab" is near


def test_an_ending_never_leaves_a_stem_as_short_as_a_slip() -> None:
    with_bu = OWN_WORDS | {"bu"}  # "Warung Bu Siti": "buku" is a book, not "bu" with "-ku"

    look = second_look("brp buku bulan ini", ASKED, with_bu)

    assert look is None or ("bu", "buku") not in look.corrected


def test_an_ending_near_a_word_that_changes_the_meaning_is_not_read() -> None:
    with_seja = OWN_WORDS | {"seja"}  # "sejaku" is "seja" with "-ku", and one slip from "sejak"

    assert second_look("brp kopi sejaku", ASKED, with_seja) is None
