"""The corpus as a specification and a gate (D38, rule 17), from financed-the-tracker's
`tests/ava/parsing/test_corpus.py` on main (f9482b5).

Every dev message pins one behaviour. The held-out set is only ever scored as a
whole, so nobody reads a failure there one message at a time and tunes to it.
"""

import pytest

from ava.parsing.corpus import DEV_CORPUS, HOLDOUT_CORPUS, CorpusMessage, Outcome, load_corpus
from ava.parsing.message import ParsedEntry, read_message
from tests.support.corpus_scoring import (
    CorpusScore,
    labelled_amount,
    rules_outcome,
    score_corpus,
    written_amount,
)

MIN_COVERAGE = 0.85  # the tracker's G2, confirmed in its docs/parser-accuracy.md


def _dev_message_id(message: CorpusMessage) -> str:
    return message.text or "(empty)"


@pytest.mark.parametrize("message", load_corpus(DEV_CORPUS), ids=_dev_message_id)
def test_dev_message_gets_its_labelled_outcome(message: CorpusMessage) -> None:
    assert rules_outcome(message.text) is message.outcome
    if message.outcome is Outcome.ENTRY:
        entry = read_message(message.text)
        assert isinstance(entry, ParsedEntry)
        assert (written_amount(entry), entry.direction, entry.category) == (
            labelled_amount(message),
            message.direction,
            message.category,
        )


@pytest.fixture(scope="module")
def holdout_score() -> CorpusScore:
    return score_corpus(load_corpus(HOLDOUT_CORPUS))


def test_holdout_has_no_wrong_amounts(holdout_score: CorpusScore) -> None:
    assert holdout_score.wrong_amounts == []


def test_holdout_has_no_false_writes(holdout_score: CorpusScore) -> None:
    assert holdout_score.false_writes == []


def test_holdout_coverage_meets_the_goal(holdout_score: CorpusScore) -> None:
    assert holdout_score.coverage >= MIN_COVERAGE


def test_a_message_in_both_sets_has_the_same_label_in_each() -> None:
    """Nine labelling-rule examples from README.md are in both sets; they must agree.

    A project training on the dev set must still drop these, or it sees held-out text.
    """
    dev_labels = {
        message.text: message.model_copy(update={"note": None})
        for message in load_corpus(DEV_CORPUS)
    }
    for message in load_corpus(HOLDOUT_CORPUS):
        dev_label = dev_labels.get(message.text)
        if dev_label is not None:
            assert dev_label == message.model_copy(update={"note": None}), message.text
