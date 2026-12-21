"""The labels: the rule baseline's, plus "other" (ops/label-studio/config.xml), and Arthur's.

The rule baseline is the simplest classifier there is: the failed step's error
type, mapped through transform/seeds/rule_labels.csv. Arthur's labels come from
a Label Studio JSON export: one choice per task, keyed by the run's request id.
"""

import csv
import json
from functools import cache
from pathlib import Path
from typing import NotRequired, TypedDict

from pipeline.classifier.runs import FailedRun

RULE_LABELS_CSV = Path(__file__).resolve().parents[3] / "transform" / "seeds" / "rule_labels.csv"
OTHER = "other"


class LabelStudioValue(TypedDict, total=False):
    """What a result holds: the picked choices for the label control."""

    choices: list[str]


class LabelStudioResult(TypedDict, total=False):
    """One control's answer in an annotation or a prediction."""

    from_name: str  # the control's name in ops/label-studio/config.xml: "label" for the choice
    to_name: str
    type: str
    value: LabelStudioValue


class LabelStudioAnnotation(TypedDict, total=False):
    """Arthur's annotation of one task, in an export."""

    was_cancelled: bool
    result: list[LabelStudioResult]


class LabelStudioPrediction(TypedDict):
    """A drafted label, shown to Arthur before he picks his own."""

    model_version: str
    result: list[LabelStudioResult]


class LabelStudioData(TypedDict):
    """What a task is about: the run, and the summary Arthur reads."""

    request_id: str
    summary: NotRequired[str]  # set by scripts/label_studio_tasks.py; not read back


class LabelStudioTask(TypedDict):
    """One task, as imported into Label Studio or exported from it."""

    data: LabelStudioData
    annotations: NotRequired[list[LabelStudioAnnotation]]  # only in an export
    predictions: NotRequired[list[LabelStudioPrediction]]  # only on runs given a draft


@cache
def rule_table() -> dict[str, str]:
    with RULE_LABELS_CSV.open(newline="") as rules:
        return {row["error_type"]: row["rule_label"] for row in csv.DictReader(rules)}


def all_labels() -> list[str]:
    return [*rule_table().values(), OTHER]


def rule_label(run: FailedRun) -> str:
    """The rule baseline: the failed step's error type, mapped; "other" if it has none."""
    error_type = run.failed_error_type()
    return rule_table().get(error_type, OTHER) if error_type else OTHER


def _chosen_label(task: LabelStudioTask) -> str | None:
    """The single choice in a task's first finished annotation, if there is one."""
    for annotation in task.get("annotations", []):
        if annotation.get("was_cancelled"):
            continue
        for result in annotation.get("result", []):
            choices = result.get("value", {}).get("choices", [])
            if result.get("from_name") == "label" and choices:
                return str(choices[0])
    return None


def read_label_studio_export(path: Path) -> dict[str, str]:
    """Arthur's label for each labelled run, by request id; unlabelled tasks are left out."""
    labelled: dict[str, str] = {}
    tasks: list[LabelStudioTask] = json.loads(path.read_text())
    for task in tasks:
        label = _chosen_label(task)
        if label is not None:
            labelled[str(task["data"]["request_id"])] = label
    return labelled
