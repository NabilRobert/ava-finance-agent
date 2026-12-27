"""Which how-to questions get a fixed help answer with no model (D124).

A question qualifies when it asks how, wants no figure, isn't about the person's own
entries (it asks to see or compare something, or names a day: bug 152), and names exactly
one topic. A topic needs its things ("data"), its action ("delete", "record", "set up"),
and none of the words that make it another question ("entry" or "last": deleting one entry
is not leaving; "send me": being sent a receipt is not attaching one). Every other
question goes on through the router, and most reach the agent, which reads the same help
page. The phrases are in ask/help_phrases.py.
"""

from dataclasses import dataclass

from ava.ask import help_phrases
from ava.ask.phrase_matching import PhraseTable, has_phrase, phrase_table
from ava.metadata.vocabulary import Route


@dataclass(frozen=True)
class HelpTopic:
    route: Route
    things: PhraseTable
    actions: PhraseTable
    other_question: PhraseTable


HOW_TO = phrase_table(help_phrases.HOW_TO)
ASKS_FOR_A_FIGURE = phrase_table(help_phrases.ASKS_FOR_A_FIGURE)
ABOUT_THEIR_ENTRIES = (
    *phrase_table(help_phrases.LOOKS_AT_ENTRIES),
    *phrase_table(help_phrases.NAMES_A_DAY_OR_PERIOD),
)
HELP_TOPICS = (
    HelpTopic(
        Route.HELP_DELETE,
        phrase_table(help_phrases.DELETE_THINGS),
        phrase_table(help_phrases.DELETE_ACTIONS),
        phrase_table(help_phrases.NOT_ALL_MY_DATA),
    ),
    HelpTopic(
        Route.HELP_RECEIPT,
        phrase_table(help_phrases.RECEIPT_THINGS),
        phrase_table(help_phrases.RECEIPT_ACTIONS),
        phrase_table(help_phrases.NOT_ATTACHING),
    ),
    HelpTopic(
        Route.HELP_CURRENCY,
        phrase_table(help_phrases.CURRENCY_THINGS),
        phrase_table(help_phrases.CURRENCY_ACTIONS),
        (),
    ),
    HelpTopic(
        Route.HELP_BUDGET,
        phrase_table(help_phrases.BUDGET_THINGS),
        phrase_table(help_phrases.BUDGET_ACTIONS),
        (),
    ),
)


def _names_topic(topic: HelpTopic, text: str) -> bool:
    if not has_phrase(topic.things, text) or has_phrase(topic.other_question, text):
        return False
    return has_phrase(topic.actions, text)


def help_route(text: str) -> Route | None:
    """The help topic a how-to question asks about; None when it asks no how, wants a
    figure, is about their own entries, or names no topic or two."""
    if not has_phrase(HOW_TO, text) or has_phrase(ASKS_FOR_A_FIGURE, text):
        return None
    if has_phrase(ABOUT_THEIR_ENTRIES, text):
        return None
    topics = [topic.route for topic in HELP_TOPICS if _names_topic(topic, text)]
    return topics[0] if len(topics) == 1 else None
