"""Scoring the classifier against Arthur's labels, beside the rule baseline (phase 3).

Macro-F1 averages each label's F1, so a rare label counts as much as a common
one: a classifier that is right only about "nothing_found" can't hide behind
it. The bar: the classifier must beat the rule by at least 10 points, or the
rule ships.
"""

from dataclasses import dataclass

BAR_POINTS = 10.0  # phase 3: the LLM must beat the rule by 10 points of macro-F1
PERCENT = 100.0


def f1_per_label(truth: list[str], predicted: list[str], labels: list[str]) -> dict[str, float]:
    """F1 for each label that appears in the truth or the predictions, as a percentage."""
    scores: dict[str, float] = {}
    for label in labels:
        hits = sum(
            1 for real, guess in zip(truth, predicted, strict=True) if real == guess == label
        )
        guessed = predicted.count(label)
        actual = truth.count(label)
        if guessed == 0 and actual == 0:
            continue  # the label never came up: it says nothing either way
        scores[label] = PERCENT * 2 * hits / (guessed + actual)
    return scores


def macro_f1(truth: list[str], predicted: list[str], labels: list[str]) -> float:
    scores = f1_per_label(truth, predicted, labels)
    return sum(scores.values()) / len(scores) if scores else 0.0


@dataclass(frozen=True)
class Verdict:
    runs: int
    rule_macro_f1: float
    classifier_macro_f1: float

    @property
    def margin(self) -> float:
        return self.classifier_macro_f1 - self.rule_macro_f1

    @property
    def classifier_ships(self) -> bool:
        return self.margin >= BAR_POINTS


def judge(truth: list[str], rule: list[str], classifier: list[str], labels: list[str]) -> Verdict:
    return Verdict(len(truth), macro_f1(truth, rule, labels), macro_f1(truth, classifier, labels))
