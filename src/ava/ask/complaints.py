"""Complaints about Yosan, read by code (D158): "aplikasinya gak bisa dibuka", "kok salah
sih", "bot bego". Each kind gets a fixed line that points to "lapor"; Yosan only suggests it
and never sends a report by itself.

The whole message is read: every word has a role (ask/complaint_words/ explains them), or it
isn't a complaint and goes on as before. So "laptopku error" (a word left over), "gajiku
kecil" and anything with an amount are never one. Words that can be about anything ("gagal",
"kecewa", "salah") count only beside what they complain about. Unsure is always no.

This only reads the message. Whoever calls it decides what comes first: the kind line, and a
question Yosan is waiting to have answered.
"""

import re
from collections.abc import Collection
from importlib.resources import files
from typing import Final, Literal

from ava.ask.kind_line import kind_line_for
from ava.ask.phrase_matching import has_phrase, phrase_table
from ava.ask.plain_tokens import LATIN_SUFFIXES, normalized
from ava.ask.role_words import RoleFile, load_phrases, phrase_lines, read_roles, spaced
from ava.metadata.code_rules import CodeRule
from ava.parsing.plan_questions import PlanTopic, read_plan_message

type ComplaintKind = Literal["broken", "wrong", "unhappy"]
type ComplaintRole = Literal[
    "yosan", "you", "part", "answer", "record", "me",
    "broken_alone", "cant", "broken", "down", "unsaved", "missing",
    "wrong_alone", "wrong", "marks", "why", "bad_alone", "bad", "fillers",
]  # fmt: skip

WORDS: Final = files("ava.ask.complaint_words")
LANGUAGES: Final = ("id", "en")  # Indonesian first; Japanese is off (D154)
ROLES: Final[tuple[ComplaintRole, ...]] = (
    "yosan", "you", "part", "answer", "record", "me",
    "broken_alone", "cant", "broken", "down", "unsaved", "missing",
    "wrong_alone", "wrong", "marks", "why", "bad_alone", "bad", "fillers",
)  # fmt: skip
PHRASES: Final = load_phrases(
    WORDS,
    [
        RoleFile[ComplaintRole]((language, f"{role}.txt"), role)
        for language in LANGUAGES
        for role in ROLES
    ],
)
GUARDS: Final = phrase_table(
    tuple(
        spaced(phrase)
        for language in LANGUAGES
        for phrase in phrase_lines(WORDS, (language, "guards.txt"))
    )
)
SPELLED_AS: Final = {
    other: word.replace("+", " ")  # "gabisa" is two words, "gak+bisa"
    for word, *others in (line.split() for line in phrase_lines(WORDS, ("id", "spellings.txt")))
    for other in others
}
YOSAN: Final[frozenset[ComplaintRole]] = frozenset({"yosan", "you"})
CAN_BREAK: Final[frozenset[ComplaintRole]] = frozenset({"yosan", "you", "part", "answer"})
CAN_BE_UNSAVED: Final[frozenset[ComplaintRole]] = frozenset({*CAN_BREAK, "record"})
CAN_BE_WRONG: Final[frozenset[ComplaintRole]] = frozenset({"yosan", "you", "answer", "record"})
COMPLAINING: Final[frozenset[ComplaintRole]] = frozenset({"marks", "why"})
LATIN_WORD: Final = re.compile(r"[a-z]+")
STRETCHED_LETTER: Final = re.compile(r"([a-z])\1{2,}")  # "lemottt"
ANY_WORD: Final = re.compile(r"\w")


def read_complaint(text: str) -> ComplaintKind | None:
    """What `text` complains about in Yosan; None when it is no complaint, or not surely one."""
    plain = _in_one_spelling(normalized(text))
    if has_phrase(GUARDS, plain):
        return None
    roles, rest = read_roles(plain, PHRASES)
    if ANY_WORD.search(rest):
        return None  # a word or a number no file holds: an entry, a question, another thing
    if plain.rstrip().endswith("?") and "why" not in roles:
        return None  # "jawabannya salah?" asks; "kok salah?" complains
    if _is_broken(roles):
        return "broken"
    if _is_wrong(roles):
        return "wrong"
    return "unhappy" if _is_unhappy(roles) else None


FIND_PAGE: Final = "find_page"  # plan_question_words/*/web_access.txt: [find_page]


def complaint_to_answer(
    text: str, *, is_reports_on: bool, rules_off: Collection[CodeRule]
) -> ComplaintKind | None:
    """The complaint Yosan answers with its line. None, unread, while its rule is off (D157) or
    reports are, with nowhere to point to; None too for a message the kind line takes, which
    always comes first (D156). Ask and the draft route, for the chats, both ask here."""
    if not is_reports_on or CodeRule.COMPLAINT in rules_off:
        return None
    if kind_line_for(text) is not None:
        return None
    return read_complaint(text)


def asks_to_open_the_web(text: str) -> bool:
    """Whether a message asks how to reach the web ("websitenya gak bisa dibuka"): where plans
    apply, the plan reader's web-access line answers that better than the complaint line, which
    stays for Yosan being down (bug 258). Both chats and Ask ask here."""
    message = read_plan_message(text)
    if message is None:
        return False
    for question in message.questions:
        if question.topic == PlanTopic.WEB_ACCESS and FIND_PAGE in question.details:
            return True
    return False


def _in_one_spelling(plain: str) -> str:
    """ "gk bs dibukaaa" as "gak bisa dibuka", so a word file writes each phrase once."""
    unstretched = STRETCHED_LETTER.sub(r"\1", plain)
    return LATIN_WORD.sub(lambda word: _first_spelling(word[0]), unstretched)


def _first_spelling(word: str) -> str:
    """A word as spellings.txt first writes it, its -ku, -mu or -nya kept: "catetanku"."""
    if word in SPELLED_AS:
        return SPELLED_AS[word]
    for ending in LATIN_SUFFIXES:
        stem = word.removesuffix(ending)
        if stem != word and stem in SPELLED_AS:
            return SPELLED_AS[stem] + ending
    return word


def _is_broken(roles: set[ComplaintRole]) -> bool:
    if "missing" in roles and "record" in roles:
        return True
    if "cant" in roles:  # "kamu gak bisa kirim foto ya" asks what Yosan can do
        return "you" not in roles
    if "broken_alone" in roles:  # "dataku lemot" is the phone's data
        return _is_not_about_me(roles, CAN_BREAK) and ("record" not in roles or "yosan" in roles)
    needs: tuple[tuple[ComplaintRole, frozenset[ComplaintRole]], ...] = (
        ("unsaved", CAN_BE_UNSAVED),
        ("broken", CAN_BREAK),
        ("down", YOSAN),
    )
    return any(role in roles and bool(roles & subjects) for role, subjects in needs)


def _is_wrong(roles: set[ComplaintRole]) -> bool:
    if "wrong_alone" in roles:
        return _is_not_about_me(roles, CAN_BE_WRONG)
    if "wrong" not in roles:
        return False
    return bool(roles & CAN_BE_WRONG) or (bool(roles & COMPLAINING) and "me" not in roles)


def _is_unhappy(roles: set[ComplaintRole]) -> bool:
    if "bad_alone" in roles:
        return _is_not_about_me(roles, YOSAN)
    return "bad" in roles and bool(roles & YOSAN)


def _is_not_about_me(roles: set[ComplaintRole], subjects: frozenset[ComplaintRole]) -> bool:
    """ "aku lemot" is about the writer; "aku kesel, yosan lemot" names Yosan."""
    return "me" not in roles or bool(roles & subjects)
