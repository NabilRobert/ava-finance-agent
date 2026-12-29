"""The approved plan answers (bot/plan_answer_texts/) as the chat tests expect them: a case's
line in one language, filled or cut at its first placeholder."""

from bot.language import Language
from bot.plan_answers import texts_for


def case_line(language: Language, where: str, variant: str = "text") -> str:
    """The line `variant` of `where`, a "topic/case", still with its placeholders."""
    topic, case = where.split("/")
    return texts_for(language).topics[topic].cases[case].root[variant]


def opening(language: Language, where: str, variant: str = "text") -> str:
    """The line up to its first placeholder: what a test can check without every value."""
    return case_line(language, where, variant).partition("{")[0]


def pointer(language: Language, topic: str) -> str:
    """The one pointer sent after a topic's general answer."""
    return texts_for(language).topics[topic].more
