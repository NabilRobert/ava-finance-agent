"""Scores the rules against the labelled corpus in src/ava/parsing/corpus/ (D38, rule 17),
from financed-the-tracker's `tests/corpus_scoring.py` on main (f9482b5).

test_corpus.py gates on these numbers. What each one means is defined in the
tracker's docs/parser-accuracy.md. A yen amount written as rupiah, or the other
way round, counts as a wrong amount.
"""

from dataclasses import dataclass, field

from ava.parsing.amount import Currency
from ava.parsing.corpus import CorpusMessage, Outcome
from ava.parsing.message import AmbiguousEntry, ParsedEntry, read_message


def written_amount(entry: ParsedEntry) -> tuple[int, Currency]:
    """The amount and its currency, with no mark read as rupiah: the corpus reader's home."""
    return entry.amount_minor, entry.currency or Currency.IDR


def labelled_amount(message: CorpusMessage) -> tuple[int | None, Currency]:
    return message.amount, Currency(message.currency)


def rules_outcome(text: str) -> Outcome:
    """What the rules do with a message, in the corpus's own words."""
    match read_message(text):
        case ParsedEntry():
            return Outcome.ENTRY
        case AmbiguousEntry():
            return Outcome.ASK
        case None:
            return Outcome.UNPARSED


@dataclass
class CorpusScore:
    """Counts over one corpus. The lists hold the message texts, so a failure names them."""

    messages: int = 0
    labelled_entries: int = 0
    labelled_money: int = 0
    written_correctly: int = 0
    wrong_amounts: list[str] = field(default_factory=list[str])
    false_writes: list[str] = field(default_factory=list[str])
    needless_questions: list[str] = field(default_factory=list[str])
    wrong_directions: list[str] = field(default_factory=list[str])
    wrong_categories: list[str] = field(default_factory=list[str])
    missed: list[str] = field(default_factory=list[str])

    @property
    def coverage(self) -> float:
        """G2: of the messages about money, the share that never needs a model."""
        return (self.labelled_money - len(self.missed)) / self.labelled_money

    @property
    def straight_write_rate(self) -> float:
        """Of the messages a reader is sure about, the share written with no question."""
        return self.written_correctly / self.labelled_entries


def _score_written_entry(score: CorpusScore, message: CorpusMessage, entry: ParsedEntry) -> None:
    if written_amount(entry) != labelled_amount(message):
        score.wrong_amounts.append(message.text)
        return
    score.written_correctly += 1
    if entry.direction != message.direction:
        score.wrong_directions.append(message.text)
    if entry.category != message.category:
        score.wrong_categories.append(message.text)


def score_corpus(messages: list[CorpusMessage]) -> CorpusScore:
    score = CorpusScore(messages=len(messages))
    for message in messages:
        result = read_message(message.text)
        is_labelled_entry = message.outcome is Outcome.ENTRY
        is_labelled_money = message.outcome is not Outcome.UNPARSED
        score.labelled_entries += is_labelled_entry
        score.labelled_money += is_labelled_money
        if isinstance(result, ParsedEntry):
            if is_labelled_entry:
                _score_written_entry(score, message, result)
            else:
                score.false_writes.append(message.text)
        elif isinstance(result, AmbiguousEntry) and is_labelled_entry:
            score.needless_questions.append(message.text)
        elif result is None and is_labelled_money:
            score.missed.append(message.text)
    return score
