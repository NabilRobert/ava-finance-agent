"""The holding reader against its labelled messages (assets phase 3: "asset messages read
right without asking: at least 90% on the holdout").

`dev.jsonl` pins the rules: every message must read as labelled. `holdout.jsonl` only
scores them; nothing is tuned on it. Both are in src/ava/parsing/holdings_corpus/.
"""

import json
from pathlib import Path

import pytest

from ava.parsing.holdings import ASK_KIND, HoldingRead, read_holding

CORPUS = Path(__file__).parent.parent / "src" / "ava" / "parsing" / "holdings_corpus"
HOLDOUT_BAR = 0.9


def _labelled(name: str) -> list[dict[str, object]]:
    lines = (CORPUS / name).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _reads_as_labelled(label: dict[str, object]) -> bool:
    read = read_holding(str(label["text"]))
    if label["outcome"] == "ask_kind":
        return read == ASK_KIND
    if label["outcome"] == "not_holding":
        return read is None
    if not isinstance(read, HoldingRead):
        return False
    got = (read.side.value, read.kind.value if read.kind else None, read.unit, read.amount_minor)
    return got == (label["side"], label["kind"], label["unit"], label["amount"])


@pytest.mark.parametrize("label", _labelled("dev.jsonl"), ids=lambda label: str(label["text"]))
def test_every_dev_message_reads_as_labelled(label: dict[str, object]) -> None:
    assert _reads_as_labelled(label), read_holding(str(label["text"]))


def test_the_holdout_reads_right_at_least_90_percent_of_the_time() -> None:
    holdout = _labelled("holdout.jsonl")
    right = sum(_reads_as_labelled(label) for label in holdout)
    assert right / len(holdout) >= HOLDOUT_BAR, f"{right} of {len(holdout)}"
