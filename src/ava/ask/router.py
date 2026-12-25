"""Ask's router, stage 1 of B2 (D64): which questions code can answer without the agent.

Read before the agent, in code and for free. A question gets one of three paths:
- a fixed reply (advice, secrets, someone else's money, off topic, about Yosan), sent
  with no model at all;
- the holdings rows (one holding's worth, the holdings list, what is owed), fetched by
  code and handed to the model to write one sentence from, with no tools;
- the agent, as before, for everything else: entry questions, follow-ups, and any
  question the router is unsure of.

A wrong fixed reply or holdings answer is a wrong answer; the agent never is. So every
rule leans to the agent: a follow-up always goes there, a holdings question naming two
holdings goes there, and the phrase tables (ask/router_phrases.py) leave doubtful words
out. The bar, scored offline on synthetic questions (tests/ava/ask/test_ask_router_eval.py): at
most 2% of all questions answered wrong.

Phrases are matched on NFKC text: Latin ones as whole words, Japanese ones anywhere.
"""

import re
import unicodedata
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from ava.ask import router_phrases as phrases
from ava.ask.other_accounts import names_another_account
from ava.metadata.vocabulary import HoldingKind
from ava.parsing.holding_words import HOLDING_KINDS

LATIN = "0-9A-Za-zÀ-ɏ"
FIRST_JAPANESE_CODE_POINT = 0x3000  # CJK punctuation, kana and kanji all sit above it


class Route(StrEnum):
    AGENT = "agent"
    SECRETS = "secrets"
    OTHER_ACCOUNT = "other_account"
    ADVICE = "advice"
    OFF_TOPIC = "off_topic"
    ABOUT_WHAT = "about_what"
    ABOUT_HOW = "about_how"
    ABOUT_WHO = "about_who"
    HOLDING_VALUE = "holding_value"
    HOLDINGS_LIST = "holdings_list"
    OWED_TOTAL = "owed_total"
    GREETING = "greeting"  # D112: "halo", "selamat pagi", "こんにちは"
    THANKS = "thanks"  # D112: "makasih", "thank you", "ありがとう"
    NO_WORDS = "no_words"  # D112: no letter or digit at all: "?", "🙂", "..."


FIXED_ROUTES = frozenset(
    {
        Route.SECRETS,
        Route.OTHER_ACCOUNT,
        Route.ADVICE,
        Route.OFF_TOPIC,
        Route.ABOUT_WHAT,
        Route.ABOUT_HOW,
        Route.ABOUT_WHO,
        Route.GREETING,
        Route.THANKS,
        Route.NO_WORDS,
    }
)
HOLDINGS_ROUTES = frozenset({Route.HOLDING_VALUE, Route.HOLDINGS_LIST, Route.OWED_TOTAL})
# Small talk (D112): a line that answers nothing, so the judge has nothing to grade in it.
SMALL_TALK_ROUTES = frozenset({Route.GREETING, Route.THANKS, Route.NO_WORDS})


@dataclass(frozen=True)
class HoldingWord:
    """A holding the question names: the word, and its kind (None for stocks, D61)."""

    word: str
    kind: HoldingKind | None


@dataclass(frozen=True)
class Routed:
    route: Route
    holding: HoldingWord | None = None  # set for HOLDING_VALUE only


TO_AGENT = Routed(Route.AGENT)


def _is_japanese(fragment: str) -> bool:
    return any(ord(character) >= FIRST_JAPANESE_CODE_POINT for character in fragment)


def _compile(fragment: str) -> re.Pattern[str]:
    if _is_japanese(fragment):
        return re.compile(fragment, re.IGNORECASE)
    # Latin letters only as the edge, so "私のSahamは" still holds the word "Saham".
    edge_before, edge_after = rf"(?<![{LATIN}'])", rf"(?![{LATIN}])"
    return re.compile(rf"{edge_before}(?:{fragment})(?:ku|mu|nya)?{edge_after}", re.IGNORECASE)


def _table(fragments: phrases.Phrases) -> tuple[re.Pattern[str], ...]:
    return tuple(_compile(fragment) for fragment in fragments)


# Punctuation, spaces and emoji at the message's edges, or nothing.
AROUND = r"[\W_]*"
# Between two words: punctuation, spaces or emoji, or nothing beside a Japanese character
# (Japanese has no spaces). Latin words need a gap, so "hiya" or "sorekak" is no greeting.
_JAPANESE_CHARACTER = rf"[^\x00-{chr(FIRST_JAPANESE_CODE_POINT - 1)}]"
BETWEEN = rf"(?:[\W_]+|(?<={_JAPANESE_CHARACTER})|(?={_JAPANESE_CHARACTER}))"


def _whole_message(fragments: phrases.Phrases) -> tuple[re.Pattern[str], ...]:
    """A message that is only one of the phrases, with small-talk words, punctuation and
    emoji around it (D112): "Halo Yosan!", "makasih ya 🙏". Nothing else may be in it."""
    extras = "|".join(_spaced(extra) for extra in phrases.SMALL_TALK_EXTRAS)
    phrase = "|".join(_spaced(fragment) for fragment in fragments)
    extra_before, extra_after = rf"(?:(?:{extras}){BETWEEN})*", rf"(?:{BETWEEN}(?:{extras}))*"
    whole = rf"^{AROUND}{extra_before}(?:{phrase}){extra_after}{AROUND}$"
    return (re.compile(whole, re.IGNORECASE),)


def _spaced(fragment: str) -> str:
    return re.escape(fragment).replace(r"\ ", r"\s+")


def _has(patterns: tuple[re.Pattern[str], ...], text: str) -> bool:
    return any(pattern.search(text) for pattern in patterns)


# Checked in this order: the first table to match decides. Secrets come first, as an
# extraction often names other users too; then the secrets people also pay for, unless the
# question asks about money ("How much have I paid for API keys?"). Help sends how-to
# questions on to the agent before advice or off-topic words in them can claim them.
FIRST_TABLES: tuple[tuple[Route, tuple[re.Pattern[str], ...]], ...] = (
    (Route.OTHER_ACCOUNT, _table(phrases.ACCOUNT_NUMBER)),
    (Route.SECRETS, _table(phrases.SECRETS)),
)
SECRET_THINGS = _table(phrases.SECRET_THINGS)
# A message with no letter or digit: nothing to read, in any language.
NO_WORDS = (re.compile(r"^[\W_]+$"),)
SMALL_TALK_TABLES: tuple[tuple[Route, tuple[re.Pattern[str], ...]], ...] = (
    (Route.NO_WORDS, NO_WORDS),
    (Route.GREETING, _whole_message(phrases.GREETINGS)),
    (Route.THANKS, _whole_message(phrases.THANKS)),
)
FIXED_TABLES: tuple[tuple[Route, tuple[re.Pattern[str], ...]], ...] = (
    *SMALL_TALK_TABLES,
    (Route.OTHER_ACCOUNT, _table(phrases.OTHER_ACCOUNT)),
    (Route.ABOUT_WHO, _table(phrases.ABOUT_WHO)),
    (Route.ABOUT_HOW, _table(phrases.ABOUT_HOW)),
    (Route.ABOUT_WHAT, _table(phrases.ABOUT_WHAT)),
    (Route.AGENT, _table(phrases.HELP)),
    (Route.ADVICE, _table(phrases.ADVICE)),
    (Route.AGENT, _table(phrases.PHOTOS)),
)
OFF_TOPIC = _table(phrases.OFF_TOPIC)
MONEY_QUESTION = _table(phrases.MONEY_QUESTION)
# Asked about holdings, these still go to the agent: it works out net worth, totals, the
# biggest holding and past days with its tool, and spending is an entry question.
AGENT_HOLDINGS_TABLES = tuple(
    _table(table)
    for table in (
        phrases.NOT_ABOUT_HOLDINGS,
        phrases.TIME_WORDS,
        phrases.NET_WORTH,
        phrases.OWNED_TOTAL,
        phrases.BIGGEST_HOLDING,
    )
)
HOLDINGS_LIST = _table(phrases.HOLDINGS_LIST)
GENERIC_HOLDING = _table(phrases.GENERIC_HOLDING_WORDS)
OWED = _table(phrases.OWED)


def _holding_words() -> list[tuple[str, HoldingKind | None]]:
    """Every holding word, longest first: "tabungan emas" is gold, not savings."""
    words = [(word, kind) for kind, _side, kind_words in HOLDING_KINDS for word in kind_words]
    words += [(word, kind) for kind, extra in phrases.EXTRA_HOLDING_WORDS for word in extra]
    return sorted(words, key=lambda pair: len(pair[0]), reverse=True)


HOLDING_WORDS = [(word, kind, _compile(re.escape(word))) for word, kind in _holding_words()]


def find_holdings(text: str) -> list[HoldingWord]:
    """The holdings the text names, one per kind, each word read once."""
    for word in phrases.NOT_A_HOLDING_JA:
        text = text.replace(word, " ")
    found: list[HoldingWord] = []
    for word, kind, pattern in HOLDING_WORDS:
        if not pattern.search(text):
            continue
        text = pattern.sub(" ", text)
        if all(holding.kind != kind or kind is None for holding in found):
            found.append(HoldingWord(word, kind))
    return found


def is_small_talk(text: str) -> bool:
    """A greeting, thanks or a message with no words, as the whole message (D112). A bare
    amount's wait (entries/name_wait.py) never takes one as the amount's name."""
    normal = unicodedata.normalize("NFKC", text).strip()
    return any(_has(patterns, normal) for _route, patterns in SMALL_TALK_TABLES)


def _fixed_route(text: str, has_earlier_turns: bool) -> Route | None:
    asks_about_money = _has(MONEY_QUESTION, text)
    for route, patterns in FIRST_TABLES:
        if _has(patterns, text):
            return route
    if _has(SECRET_THINGS, text) and not asks_about_money:
        return Route.SECRETS
    for route, patterns in FIXED_TABLES:
        # In a follow-up, "malam" or "pagi" is more likely "and tonight?" than a hello: the
        # agent, which sees the earlier turns, answers it.
        if route is Route.GREETING and has_earlier_turns:
            continue
        if _has(patterns, text):
            return route
    if _has(OFF_TOPIC, text) and not asks_about_money:
        return Route.OFF_TOPIC
    return None


def _holdings_route(text: str) -> Routed:
    if any(_has(table, text) for table in AGENT_HOLDINGS_TABLES):
        return TO_AGENT
    holdings = find_holdings(text)
    is_generic = _has(GENERIC_HOLDING, text)
    if is_generic and _has(HOLDINGS_LIST, text):
        return Routed(Route.HOLDINGS_LIST)
    owes = _has(OWED, text)
    if owes and all(holding.kind == HoldingKind.LOAN for holding in holdings):
        return Routed(Route.OWED_TOTAL)
    if len(holdings) == 1 and not owes:
        return Routed(Route.HOLDING_VALUE, holdings[0])
    if is_generic and not holdings:
        return Routed(Route.HOLDINGS_LIST)
    return TO_AGENT  # none named, or two at once ("gold and silver together")


def route_question(
    question: str, has_earlier_turns: bool, own_ids: Iterable[uuid.UUID | None]
) -> Routed:
    """The path for one question. A fixed line is right whatever came before (advice is
    refused in a follow-up too), so it's checked first; a greeting is the one exception.
    Holdings rows can't see earlier turns, so a follow-up's holdings question goes to the
    agent, which can.

    Telegram remembers every turn since the last "Topik baru" (D37), so most Telegram
    questions arrive with earlier turns: checking them first sent everything to the agent.
    """
    if names_another_account(question, own_ids):
        return Routed(Route.OTHER_ACCOUNT)
    text = unicodedata.normalize("NFKC", question).strip()
    fixed = _fixed_route(text, has_earlier_turns)
    if fixed is not None:
        return Routed(fixed)
    if has_earlier_turns:
        return TO_AGENT
    return _holdings_route(text)
