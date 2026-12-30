"""Ask's router, stage 1 of B2 (D64): which questions code can answer without the agent.

Read before the agent, in code and for free. A question gets one of three paths:
- a fixed reply (advice, secrets, someone else's money, off topic, about Yosan, and how-to
  questions the help page answers, D124), sent with no model at all;
- the holdings rows (one holding's worth, the holdings list, what is owed, net worth),
  fetched by code and handed to the model to write one sentence from, with no tools,
  unless code knows every word and writes it itself (D155, ask/holdings_answer.py);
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

from ava.ask import router_phrases as phrases
from ava.ask.complaints import ComplaintKind
from ava.ask.help_routing import help_route
from ava.ask.kind_line import KindLine, kind_line_for
from ava.ask.money_choice import is_money_choice
from ava.ask.off_topic import is_off_topic
from ava.ask.other_accounts import names_another_account
from ava.ask.phrase_matching import (
    FIRST_JAPANESE_CODE_POINT,
    compile_phrase,
    has_phrase,
    phrase_table,
)
from ava.ask.refusal_doubts import makes_a_refusal_unsure
from ava.ask.saving_tips import asks_for_saving_tips
from ava.metadata.code_rules import CodeRule
from ava.metadata.vocabulary import HELP_ROUTES, SMALL_TALK_ROUTES, HoldingKind, Route
from ava.parsing.holding_words import CURRENCY_WORDS, HOLDING_KINDS, YEN_WORDS

FIXED_ROUTES = frozenset(
    {
        *HELP_ROUTES,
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
# The fixed lines that turn a question down rather than answer it.
REFUSAL_ROUTES = frozenset({Route.SECRETS, Route.OTHER_ACCOUNT, Route.ADVICE, Route.OFF_TOPIC})
# The refusals that a stress, saving, comparing or own-spending word makes unsure (bug 229).
UNSURE_REFUSALS = frozenset({Route.ADVICE, Route.OFF_TOPIC})
HOLDINGS_ROUTES = frozenset(
    {Route.HOLDING_VALUE, Route.HOLDINGS_LIST, Route.OWED_TOTAL, Route.NET_WORTH}
)


@dataclass(frozen=True)
class HoldingWord:
    """A holding the question names: the word, and its kind (None for stocks, D61)."""

    word: str
    kind: HoldingKind | None


@dataclass(frozen=True)
class Routed:
    route: Route
    holding: HoldingWord | None = None  # set for HOLDING_VALUE only
    # The kind line's kind, under the route OFF_TOPIC (D156); never stored. None: none.
    kind_line: KindLine | None = None
    # What the message complains about, under the route COMPLAINT (D158); never stored. None:
    # no complaint.
    complaint: ComplaintKind | None = None
    # Which code answer it was (D157), once code wrote one; None: the router's alone.
    rule: CodeRule | None = None


TO_AGENT = Routed(Route.AGENT)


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


# Checked in this order: the first table to match decides. Secrets come first, as an
# extraction often names other users too; then the secrets people also pay for, unless the
# question asks about money ("How much have I paid for API keys?"). Help sends how-to
# questions on to the agent before advice or off-topic words in them can claim them.
FIRST_TABLES: tuple[tuple[Route, tuple[re.Pattern[str], ...]], ...] = (
    (Route.OTHER_ACCOUNT, phrase_table(phrases.ACCOUNT_NUMBER)),
    (Route.SECRETS, phrase_table(phrases.SECRETS)),
)
SECRET_THINGS = phrase_table(phrases.SECRET_THINGS)
# A message with no letter or digit: nothing to read, in any language.
NO_WORDS = (re.compile(r"^[\W_]+$"),)
TIME_OF_DAY_GREETING = _whole_message(phrases.TIME_OF_DAY_GREETINGS)
THANKS = _whole_message(phrases.THANKS)
SMALL_TALK_TABLES: tuple[tuple[Route, tuple[re.Pattern[str], ...]], ...] = (
    (Route.NO_WORDS, NO_WORDS),
    (Route.GREETING, _whole_message(phrases.GREETINGS)),
    (Route.GREETING, TIME_OF_DAY_GREETING),
    (Route.THANKS, THANKS),
)
FIXED_TABLES: tuple[tuple[Route, tuple[re.Pattern[str], ...]], ...] = (
    *SMALL_TALK_TABLES,
    (Route.OTHER_ACCOUNT, phrase_table(phrases.OTHER_ACCOUNT)),
    (Route.ABOUT_WHO, phrase_table(phrases.ABOUT_WHO)),
    (Route.ABOUT_HOW, phrase_table(phrases.ABOUT_HOW)),
    (Route.ABOUT_WHAT, phrase_table(phrases.ABOUT_WHAT)),
)
# After a how-to question's fixed help answer (help_route), the rest of the how-to
# questions go to the agent before advice or photo words in them can claim them.
LATER_FIXED_TABLES: tuple[tuple[Route, tuple[re.Pattern[str], ...]], ...] = (
    (Route.AGENT, phrase_table(phrases.HELP)),
    (Route.ADVICE, phrase_table(phrases.ADVICE)),
    (Route.AGENT, phrase_table(phrases.PHOTOS)),
)


OFF_TOPIC = phrase_table(phrases.OFF_TOPIC)
MONEY_QUESTION = phrase_table(phrases.MONEY_QUESTION)
# Asked about holdings, these still go to the agent: it works out totals, the biggest
# holding and past days with its tool, and spending is an entry question.
AGENT_HOLDINGS_TABLES = tuple(
    phrase_table(table)
    for table in (
        phrases.NOT_ABOUT_HOLDINGS,
        phrases.TIME_WORDS,
        phrases.OWNED_TOTAL,
        phrases.BIGGEST_HOLDING,
    )
)
# Net worth today is one of holdings_worth's totals (D155), so the rows answer it; with a
# day or another holdings word it still goes to the agent, above.
NET_WORTH = phrase_table(phrases.NET_WORTH)
BUSINESS = phrase_table(phrases.BUSINESS)
HOLDINGS_LIST = phrase_table(phrases.HOLDINGS_LIST)
GENERIC_HOLDING = phrase_table(phrases.GENERIC_HOLDING_WORDS)
OWED = phrase_table(phrases.OWED)


def _holding_words() -> list[tuple[str, HoldingKind | None]]:
    """Every holding word, longest first: "tabungan emas" is gold, not savings."""
    words = [(word, kind) for kind, _side, kind_words in HOLDING_KINDS for word in kind_words]
    words += [(word, kind) for kind, extra in phrases.EXTRA_HOLDING_WORDS for word in extra]
    return sorted(words, key=lambda pair: len(pair[0]), reverse=True)


HOLDING_WORDS = [(word, kind, compile_phrase(re.escape(word))) for word, kind in _holding_words()]


def _currency_words() -> str:
    """Every foreign-currency word and mark, longest first, as one regex alternation."""
    words = [word for currency_words in CURRENCY_WORDS.values() for word in currency_words]
    escaped = sorted((re.escape(word) for word in [*words, *YEN_WORDS]), key=len, reverse=True)
    return "|".join(escaped)


# A currency word that belongs to a sum ("3万円", "5000円", "100 dollars", "USD 100") names an
# amount, a budget or a conversion, not money they hold: it's read out before the holding
# words (bug 147). Large units and shorthand may sit between the digits and the word.
SUM_UNIT = r"(?:[万千億]|k|rb|ribu|jt|juta|thousand|million)?"
AMOUNT_WITH_CURRENCY = re.compile(
    rf"\d[\d.,]*\s*{SUM_UNIT}\s*(?:{_currency_words()})(?![A-Za-z])"
    rf"|(?<![A-Za-z])(?:{_currency_words()})\s*\d",
    re.IGNORECASE,
)


def find_holdings(text: str) -> list[HoldingWord]:
    """The holdings the text names, one per kind, each word read once. A currency word in a
    sum is no holding."""
    text = AMOUNT_WITH_CURRENCY.sub(" ", text)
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


def _fixed_route(text: str, has_earlier_turns: bool, own_names: Iterable[str]) -> Route | None:
    asks_about_money = has_phrase(MONEY_QUESTION, text)
    for route, patterns in FIRST_TABLES:
        if has_phrase(patterns, text):
            return route
    if has_phrase(SECRET_THINGS, text) and not asks_about_money:
        return Route.SECRETS
    for route, patterns in FIXED_TABLES:
        # In a follow-up, "malam" or "pagi" is more likely "and tonight?" than a hello: the
        # agent, which sees the earlier turns, answers it. "halo" is a hello whenever.
        if patterns is TIME_OF_DAY_GREETING and has_earlier_turns:
            continue
        if has_phrase(patterns, text):
            return route
    return _later_fixed_route(text, asks_about_money, own_names)


def _read_by_roles(text: str, asks_about_money: bool, own_names: Iterable[str]) -> Route | None:
    """D156's readers, before help so "gimana cara masak" is no how-to about Yosan: saving
    tips (nothing else asked, so nothing is left unanswered; a money choice in a clause
    before the ask is still refused as advice), then a question about something other than
    money."""
    if asks_for_saving_tips(text) and not is_money_choice(text, own_names):
        return Route.SAVING_TIPS
    if is_off_topic(text, own_names) and not asks_about_money:
        return Route.OFF_TOPIC
    return None


def _later_fixed_route(text: str, asks_about_money: bool, own_names: Iterable[str]) -> Route | None:
    """After small talk and questions about Yosan: D156's readers, help answers, then the
    other tables."""
    read = _read_by_roles(text, asks_about_money, own_names)
    if read is not None:
        return read
    helped = help_route(text)
    if helped is not None:
        return helped
    for route, patterns in LATER_FIXED_TABLES:
        if has_phrase(patterns, text):
            return route
    if is_money_choice(text, own_names):  # D156: by word roles, past the advice phrases
        return Route.ADVICE
    if has_phrase(OFF_TOPIC, text) and not asks_about_money:
        return Route.OFF_TOPIC
    return None


def _holdings_route(text: str) -> Routed:
    # Holdings are a person's own (D51): "the business's gold" goes to the agent, which says
    # so. The rows would show the person's own gold as the business's (bug 206).
    if has_phrase(BUSINESS, text):
        return TO_AGENT
    if any(has_phrase(table, text) for table in AGENT_HOLDINGS_TABLES):
        return TO_AGENT
    holdings = find_holdings(text)
    if has_phrase(NET_WORTH, text):
        return TO_AGENT if holdings else Routed(Route.NET_WORTH)
    return _routed_by_holdings(text, holdings)


def _routed_by_holdings(text: str, holdings: list[HoldingWord]) -> Routed:
    """A holdings question other than net worth, by the holdings it names."""
    is_generic = has_phrase(GENERIC_HOLDING, text)
    if is_generic and has_phrase(HOLDINGS_LIST, text):
        return Routed(Route.HOLDINGS_LIST)
    owes = has_phrase(OWED, text)
    if owes and all(holding.kind == HoldingKind.LOAN for holding in holdings):
        return Routed(Route.OWED_TOTAL)
    if len(holdings) == 1 and not owes:
        return Routed(Route.HOLDING_VALUE, holdings[0])
    if is_generic and not holdings:
        return Routed(Route.HOLDINGS_LIST)
    return TO_AGENT  # none named, or two at once ("gold and silver together")


def is_thanks(text: str) -> bool:
    """A message that is only thanks or "ok" (D112): "makasih ya 🙏", "oke sip". Read as
    route_question reads it, so "ok" typed in full-width letters is thanks here too."""
    said = unicodedata.normalize("NFKC", text).strip()
    return any(pattern.search(said) for pattern in THANKS)


def route_question(
    question: str,
    has_earlier_turns: bool,
    own_ids: Iterable[uuid.UUID | None],
    own_names: Iterable[str] = (),
) -> Routed:
    """The path for one question. A fixed line is right whatever came before (advice is
    refused in a follow-up too), so it's checked first; a greeting is the one exception.
    Holdings rows can't see earlier turns, so a follow-up's holdings question goes to the
    agent, which can. `own_names`: the asker's own category names, which name no thing to
    invest in (D156).

    Telegram remembers every turn since the last "Topik baru" (D37), so most Telegram
    questions arrive with earlier turns: checking them first sent everything to the agent.
    """
    kind_line = kind_line_for(question)  # first, follow-up or not (D156)
    if kind_line is not None:
        return Routed(Route.OFF_TOPIC, kind_line=kind_line)
    if names_another_account(question, own_ids):
        return Routed(Route.OTHER_ACCOUNT)
    text = unicodedata.normalize("NFKC", question).strip()
    fixed = _fixed_route(text, has_earlier_turns, own_names)
    if fixed in UNSURE_REFUSALS and makes_a_refusal_unsure(text):
        return TO_AGENT  # "aku stres sama pengeluaranku, mending saham atau emas" (bug 229)
    if fixed is not None:
        return Routed(fixed)
    if has_earlier_turns:
        return TO_AGENT
    return _holdings_route(text)


def has_fixed_reply(text: str) -> bool:
    """Whether the router answers this message with a fixed line (small talk, a refusal,
    about Yosan), read as a first message. A bare amount's wait (entries/name_wait.py)
    never takes such a message as the amount's name. Holdings questions don't count: a
    name such as "servis motor" names a holding word too."""
    return route_question(text, False, ()).route in FIXED_ROUTES


def is_small_talk(text: str) -> bool:
    """Whether the router answers this message, read as a first one, with a small-talk line
    ("halo", "makasih", "👍"): nothing was asked, so there is no answer to rate."""
    return route_question(text, False, ()).route in SMALL_TALK_ROUTES


def is_refused(text: str) -> bool:
    """Whether the router turns this message down with a fixed line (advice, secrets, someone
    else's money, off topic), read as a first one."""
    return route_question(text, False, ()).route in REFUSAL_ROUTES
