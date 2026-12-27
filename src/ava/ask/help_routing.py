"""Which how-to questions get a fixed help answer with no model (D124).

A question qualifies when it asks how and names exactly one topic: the topic's thing
("data", "yen") and its action ("delete", "record"), with no word left over once those, the
how-to words and the filler words are taken out. Any other word ("coffee", "old",
"yesterday", "send me") makes it a question about the person's own entries, so it goes on
through the router and most likely to the agent, which reads the same help page (bug 152).
The phrases are in ask/help_phrases.py.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import chain

from ava.ask import help_phrases
from ava.ask.phrase_matching import LATIN, PhraseTable, has_phrase, phrase_table
from ava.metadata.vocabulary import Route


@dataclass(frozen=True)
class HelpTopic:
    route: Route
    things: PhraseTable
    actions: PhraseTable


HOW_TO = phrase_table(help_phrases.HOW_TO)
FILLER = phrase_table(help_phrases.FILLER)
JAPANESE_ENDINGS = frozenset(help_phrases.JAPANESE_ENDINGS)
HELP_TOPICS = (
    HelpTopic(
        Route.HELP_DELETE,
        phrase_table(help_phrases.DELETE_THINGS),
        phrase_table(help_phrases.DELETE_ACTIONS),
    ),
    HelpTopic(
        Route.HELP_RECEIPT,
        phrase_table(help_phrases.RECEIPT_THINGS),
        phrase_table(help_phrases.RECEIPT_ACTIONS),
    ),
    HelpTopic(
        Route.HELP_CURRENCY,
        phrase_table(help_phrases.CURRENCY_THINGS),
        phrase_table(help_phrases.CURRENCY_ACTIONS),
    ),
    HelpTopic(
        Route.HELP_BUDGET,
        phrase_table(help_phrases.BUDGET_THINGS),
        phrase_table(help_phrases.BUDGET_ACTIONS),
    ),
)

LATIN_CHARACTER = re.compile(rf"[{LATIN}]")
KANJI_OR_KATAKANA = re.compile(r"[\u3005\u30a1-\u30fa\u30fc\u4e00-\u9fff]")
HIRAGANA_RUN = re.compile(r"[\u3041-\u309f]+")


def _matched_spans(tables: tuple[PhraseTable, ...], text: str) -> Iterator[tuple[int, int]]:
    for pattern in chain.from_iterable(tables):
        for match in pattern.finditer(text):
            yield match.span()


def _without(text: str, tables: tuple[PhraseTable, ...]) -> str:
    """The text with every match blanked out, so what's left can be read for words."""
    kept = list(text)
    for start, end in _matched_spans(tables, text):
        kept[start:end] = " " * (end - start)
    return "".join(kept)


def _is_only_endings(run: str) -> bool:
    """Whether a hiragana run splits wholly into known particles and endings."""
    splits_up_to = [True] + [False] * len(run)
    for end in range(1, len(run) + 1):
        splits_up_to[end] = any(
            splits_up_to[start] and run[start:end] in JAPANESE_ENDINGS for start in range(end)
        )
    return splits_up_to[-1]


def _has_word_left(rest: str) -> bool:
    if LATIN_CHARACTER.search(rest) or KANJI_OR_KATAKANA.search(rest):
        return True
    return not all(_is_only_endings(run) for run in HIRAGANA_RUN.findall(rest))


def _asks_only_about(topic: HelpTopic, text: str) -> bool:
    if not has_phrase(topic.things, text) or not has_phrase(topic.actions, text):
        return False
    rest = _without(text, (HOW_TO, FILLER, topic.things, topic.actions))
    return not _has_word_left(rest)


def help_route(text: str) -> Route | None:
    """The help topic a how-to question asks about; None when it asks no how, names no
    topic or two, or has a word no topic knows."""
    if not has_phrase(HOW_TO, text):
        return None
    topics = [topic.route for topic in HELP_TOPICS if _asks_only_about(topic, text)]
    return topics[0] if len(topics) == 1 else None
