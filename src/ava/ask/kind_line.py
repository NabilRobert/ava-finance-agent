"""The kind line (D156): someone who says they want to die or hurt themselves gets one fixed,
kind reply, by code, before every other route and in a follow-up too. So does heavy stress or
despair ("aku stres banget sama utang") when the message asks nothing about money; with a
money question or an amount beside it ("stres, pengeluaran aku bulan ini berapa") the figures
or the entry come as ever. A count is no amount: "utang di 5 tempat, aku stres" gets the
line. Yosan doesn't counsel: the line says sorry, says she can't help with this, and lists who
can. When the message is about debt or a lender, OJK's number is added.

Nothing marks the person. The question is recorded as an ordinary off_topic one, and the
request, its grades and its logs read like any off_topic refusal's. Whether a message gets the
line is worked out again from its words whenever it matters: to skip the limits and the
judge (ask/answer.py), to keep it from the model in a later turn (ask/chat_memory.py).

Words and texts are data in ask/kind_line_words/. The model's own rule (ask/prompts.py)
gives the same line, for words these lists don't know.
"""

import re
import tomllib
from importlib.resources import files
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from ava.ask.kind_line_parts import built_phrases
from ava.ask.phrase_matching import compile_phrase
from ava.ask.plain_tokens import normalized
from ava.ask.role_words import RoleFile, RolePhrase, load_phrases, phrase_lines, read_roles, spaced
from ava.languages import detected_language
from ava.offered_languages import is_offered
from ava.parsing.amount import names_an_amount

type KindRole = Literal["harm", "despair", "hounded", "debt", "money_asks"]
# Which kind line a message gets: the plain one, or the one ending with OJK's number.
type KindLine = Literal["plain", "about_debt"]
KIND_LINES_LONGEST_FIRST: Final[tuple[KindLine, ...]] = ("about_debt", "plain")

WORDS: Final = files("ava.ask.kind_line_words")
LANGUAGES: Final = ("id", "en")  # Indonesian first; Japanese is off (D154)
ROLES: Final[tuple[KindRole, ...]] = ("harm", "despair", "hounded", "debt", "money_asks")


def _spellings() -> dict[str, tuple[str, ...]]:
    """Each word of spellings.txt with its other spellings: "hidup" -> ("idup",)."""
    spellings: dict[str, tuple[str, ...]] = {}
    for language in LANGUAGES:
        for line in phrase_lines(WORDS, (language, "spellings.txt")):
            word, *others = line.split()
            spellings[word] = tuple(others)
    return spellings


def _with_spellings(phrases: list[RolePhrase[str]]) -> list[RolePhrase[str]]:
    """`phrases` and each one again with a word in another spelling, longest first (bug 232)."""
    spelled = list(phrases)
    for phrase in phrases:
        for word, others in SPELLINGS.items():
            if word not in phrase.phrase.split():
                continue
            for other in others:
                text = re.sub(rf"\b{word}\b", other, phrase.phrase)
                spelled.append(RolePhrase(text, phrase.role, compile_phrase(spaced(text))))
    return sorted(spelled, key=lambda phrase: len(phrase.phrase), reverse=True)


SPELLINGS: Final = _spellings()
NOT_HARM: Final = _with_spellings(
    load_phrases(
        WORDS, [RoleFile((language, "not_harm.txt"), "not_harm") for language in LANGUAGES]
    )
)
# What not_harm takes stands as a thing, a word, never a clause start a spoken phrase needs:
# "hp mau mati" is no speaker about to die.
THING: Final = "_"
# A digit written for the letter it looks like, between two letters: "m4ti", "b3nci".
LETTER_OF_DIGIT: Final = {"4": "a", "1": "i", "0": "o", "3": "e"}
DIGIT_FOR_LETTER: Final = re.compile(rf"(?<=[a-z])[{''.join(LETTER_OF_DIGIT)}](?=[a-z])")
WORD: Final = re.compile(r"\S+")
REPEATED_LETTER: Final = re.compile(r"([a-z])\1+")
# The built phrase is read first: it is longer than any fixed one it holds.
PHRASES: Final = [
    *built_phrases(WORDS),
    *load_phrases(
        WORDS,
        [
            RoleFile[KindRole]((language, f"{role}.txt"), role)
            for language in LANGUAGES
            for role in ROLES
        ],
    ),
]


class KindText(BaseModel):
    """One language's kind line, as lines.toml writes it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    opening: str
    helps: tuple[str, ...]
    about_debt: str


def _texts() -> dict[str, KindText]:
    read = tomllib.loads(WORDS.joinpath("lines.toml").read_text())
    texts = {language: KindText.model_validate(read[language]) for language in LANGUAGES}
    # Japanese is off (D154), but the answer languages still name it: someone asking in
    # Japanese while it is on reads the English line, which names an Indonesian number anyway.
    return {**texts, "ja": texts["en"]}


TEXTS: Final = _texts()


def kind_line_for(text: str) -> KindLine | None:
    """Which kind line `text` gets; None when it gets none."""
    plain = normalized(text)
    roles, rest = _read(plain)
    if not roles & {"harm", "despair", "hounded"}:
        # "akuu pengen matii", "pengen m4ti": read once more with the spelling folded; the
        # amounts are still read from the message as written
        roles |= _read(folded(plain))[0]
    asks_about_money = "money_asks" in roles or names_an_amount(rest)
    is_in_despair = bool(roles & {"despair", "hounded"}) and not asks_about_money
    if is_in_despair and "harm" not in roles:
        # Here, not at the top: the recipe and holdings lexicons import the router, which
        # imports this module.
        from ava.ask.figure_asks import asks_about_figures, names_money

        # A question about figures (bug 233) or money named (bug 235) beside stress goes to a
        # reader or the model, which has the same line; never beside harm. Money is looked for
        # outside the line's own phrases: "tabungan habis semua", "ga bisa bayar utang" keep it.
        is_in_despair = not (asks_about_figures(text) or names_money(rest))
    if "harm" not in roles and not is_in_despair:
        return None
    return "about_debt" if roles & {"debt", "hounded"} else "plain"


def _read(plain: str) -> tuple[set[KindRole], str]:
    """The roles in `plain`, and what is left of it."""
    for phrase in NOT_HARM:  # first, so "hp mati aja terus" is a phone, not harm
        plain = phrase.pattern.sub(THING, plain)
    return read_roles(plain, PHRASES)


def folded(plain: str) -> str:
    """`plain` with each run of a repeated letter as one ("matii") and a digit standing for a
        letter, between two letters, as that letter ("m4ti"). A digit with no letter on one side
        stays, and so does a word that is an amount ("100rb", "rp1jt"), so amounts and codes
    ("p2p") keep their digits. Read only by the
        kind line: "tinggal" folds to "tingal", which no other reader knows."""
    swapped = WORD.sub(lambda word: _letters_for_digits(word.group(0)), plain)
    return REPEATED_LETTER.sub(r"\1", swapped)


def _letters_for_digits(word: str) -> str:
    """`word` with its look-alike digits as letters, unless it is an amount ("rp1jt")."""
    if names_an_amount(word):
        return word
    return DIGIT_FOR_LETTER.sub(lambda found: LETTER_OF_DIGIT[found.group(0)], word)


def kind_line_text(text: str, own_language: str) -> str | None:
    """The kind line `text` gets, in the language Ask would answer it in: the message's own
    when it is one Yosan offers, else `own_language` (request/owners.py: question_language).
    So an entry beside the line, which never reaches Ask, reads it as Ask's answer would.
    None when `text` gets no line."""
    kind = kind_line_for(text)
    if kind is None:
        return None
    found = detected_language(text)
    return kind_text(kind, str(found) if is_offered(found) else own_language)


def kind_text(kind: KindLine, language: str) -> str:
    """The kind line in `language`, as a numbered list; OJK's item last, when about debt."""
    words = TEXTS[language]
    helps = [*words.helps, words.about_debt] if kind == "about_debt" else list(words.helps)
    numbered = [f"{number}. {help_line}" for number, help_line in enumerate(helps, start=1)]
    return "\n".join([words.opening, *numbered])


def whole_kind_text_in(answer: str) -> str | None:
    """The whole fixed kind text the answer holds, in any language, exactly as kind_text
    writes it; None when it holds none (bug 251). The model is told the text and often sends
    it itself, sometimes twice or under other words: the answer is then that text alone. An
    answer that only shares a line with it holds none. The longer text, about debt, which
    starts with the plain one, is looked for first."""
    for language in TEXTS:
        for kind in KIND_LINES_LONGEST_FIRST:
            text = kind_text(kind, language)
            if text in answer:
                return text
    return None


def is_kind_text(answer: str) -> bool:
    """Whether the answer is a whole kind text and nothing else, as it was kept."""
    return bool(answer) and whole_kind_text_in(answer) == answer
