"""Whether a topic word is the plan's (D147, bug 202). A word marked "+" needs a plan word
beside it, "?" a plan word or a word that asks, and "!" (an action) company of either kind.
A plan question that stands on its own, or two words of one topic, vouch for the rest.
"""

from collections import Counter

from ava.parsing.plan_question_lexicon import PlanPhrase


def wants_a_plan_word(phrase: PlanPhrase, is_asking: bool) -> bool:
    """Whether `phrase` still lacks the plan word it needs: "bayar kurang 5rb" is an entry,
    "bayar kurang 5rb gimana" asks about a payment (bug 202)."""
    return phrase.needs_plan_word or (phrase.needs_plan_word_or_asking and not is_asking)


def has_a_topic_said_twice(phrases: list[PlanPhrase]) -> bool:
    """Two marked words of one topic vouch for each other: "promo" and "tahun baru",
    "otomatis" and "kepotong". Not actions, and not words that wait for an asking word,
    so "transfer kurang 10rb" stays an entry (bug 202)."""
    counted = Counter(
        phrase.topic
        for phrase in phrases
        if not (phrase.is_action or phrase.needs_plan_word_or_asking)
    )
    return any(times >= 2 for times in counted.values())


def stands_on_its_own(phrase: PlanPhrase, is_asking: bool) -> bool:
    """A question that needs no plan word. Actions never vouch: "gak mau upgrade" is turned
    away, not a plan message."""
    needs_one = wants_a_plan_word(phrase, is_asking)
    return not (phrase.is_action or needs_one or phrase.needs_company)
