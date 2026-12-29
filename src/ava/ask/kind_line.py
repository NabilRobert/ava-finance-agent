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

import tomllib
from importlib.resources import files
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from ava.ask.kind_line_parts import wish_then_not_living
from ava.ask.plain_tokens import normalized
from ava.ask.role_words import BLANK, RoleFile, load_phrases, read_roles
from ava.languages import detected_language
from ava.offered_languages import is_offered
from ava.parsing.amount import clean_text, find_amounts

type KindRole = Literal["harm", "despair", "hounded", "debt", "money_asks"]
# Which kind line a message gets: the plain one, or the one ending with OJK's number.
type KindLine = Literal["plain", "about_debt"]

WORDS: Final = files("ava.ask.kind_line_words")
LANGUAGES: Final = ("id", "en")  # Indonesian first; Japanese is off (D154)
ROLES: Final[tuple[KindRole, ...]] = ("harm", "despair", "hounded", "debt", "money_asks")
NOT_HARM: Final = load_phrases(
    WORDS, [RoleFile((language, "not_harm.txt"), "not_harm") for language in LANGUAGES]
)
# The built phrase is read first: it is longer than any fixed one it holds.
PHRASES: Final = [
    *wish_then_not_living(WORDS, "harm"),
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
    rest = normalized(text)
    for phrase in NOT_HARM:  # first, so "hp mati aja terus" is a phone, not harm
        rest = phrase.pattern.sub(BLANK, rest)
    roles, rest = read_roles(rest, PHRASES)
    asks_about_money = "money_asks" in roles or names_an_amount(rest)
    is_in_despair = bool(roles & {"despair", "hounded"}) and not asks_about_money
    if "harm" not in roles and not is_in_despair:
        return None
    return "about_debt" if roles & {"debt", "hounded"} else "plain"


def names_an_amount(text: str) -> bool:
    """Whether `text` holds an amount: one with a unit or a mark ("20rb", "Rp50.000"), or
    digits too big to be a count ("50000"). A count or a day is none: "utang di 5 tempat",
    "tgl 25" and "3 bulan" leave stress its line (fix 3)."""
    found = find_amounts(clean_text(text))
    return any(not amount.is_bare or isinstance(amount.value, int) for amount in found)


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
