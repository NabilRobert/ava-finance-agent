"""The labels: the rule baseline's, plus "other" (ops/label-studio/config.xml), and Arthur's.

The rule baseline is the simplest classifier there is: the failed step's error
type, mapped through transform/seeds/rule_labels.csv. Arthur's labels come from
a Label Studio JSON export: one choice per task, keyed by the run's request id.
"""

import csv
import json
from functools import cache
from pathlib import Path
from typing import Any

from pipeline.classifier.runs import FailedRun

RULE_LABELS_CSV = Path(__file__).resolve().parents[3] / "transform" / "seeds" / "rule_labels.csv"
OTHER = "other"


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


def _chosen_label(task: dict[str, Any]) -> str | None:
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
    for task in json.loads(path.read_text()):
        label = _chosen_label(task)
        if label is not None:
            labelled[str(task["data"]["request_id"])] = label
    return labelled
