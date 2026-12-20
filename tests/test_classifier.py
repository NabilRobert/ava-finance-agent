"""The failure classifier (P8): metadata in, one label out, scored against the rule baseline."""

import json
from pathlib import Path
from typing import Any

import duckdb
import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from typer.testing import CliRunner

from pipeline import cli
from pipeline.classifier.evaluate import Verdict, judge, macro_f1
from pipeline.classifier.labels import all_labels, read_label_studio_export, rule_label
from pipeline.classifier.model import Spend, SpendCapReachedError, build_agent, classify
from pipeline.classifier.run_eval import evaluate, report
from pipeline.classifier.runs import (
    BenchmarkRun,
    BenchmarkStep,
    FailedRun,
    Step,
    describe,
    from_benchmark,
    load_failed_runs,
)

QUESTION = "berapa pengeluaran kopi bulan ini?"
FAILED_ID = "00000000-0000-0000-0000-000000000001"
SUCCEEDED_ID = "00000000-0000-0000-0000-000000000002"


def _run(request_id: str = "r1", error_type: str = "empty_retrieval") -> FailedRun:
    steps = (
        Step("gate", 1, "succeeded", None, 3),
        Step("find_entries", 1, "failed", error_type, 40),
    )
    return FailedRun(request_id, "ask", "personal", steps)


def _replying(*replies: str) -> FunctionModel:
    """A model that gives these replies in turn: $0, no network."""
    remaining = list(replies)

    def reply(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[TextPart(remaining.pop(0))])

    return FunctionModel(reply)


def _benchmark_run(request_id: str, error_type: str) -> BenchmarkRun:
    step: BenchmarkStep = {
        "step_kind": "find_entries",
        "attempt": 1,
        "status": "failed",
        "error_type": error_type,
        "latency_ms": 12,
    }
    return {
        "request_id": request_id,
        "context": "personal",
        "question_kind": "total",
        "question": QUESTION,
        "steps": [step],
    }


def _export(labels: dict[str, str | None]) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    for request_id, label in labels.items():
        result = [{"from_name": "label", "value": {"choices": [label]}}] if label else []
        tasks.append({"data": {"request_id": request_id}, "annotations": [{"result": result}]})
    return tasks


def test_the_classifier_never_sees_the_question() -> None:
    run = from_benchmark(_benchmark_run("r1", "empty_retrieval"))
    text = describe(run)
    assert QUESTION not in text and "kopi" not in text
    assert "This ask request (personal) failed." in text
    assert "find_entries (attempt 1): FAILED: empty_retrieval" in text


def test_the_rule_reads_the_failed_steps_error_type() -> None:
    assert rule_label(_run(error_type="timeout")) == "model_slow"
    assert rule_label(FailedRun("r", "ask", "personal", ())) == "other"


def test_arthurs_labels_are_read_and_unlabelled_tasks_skipped(tmp_path: Path) -> None:
    export = tmp_path / "export.json"
    export.write_text(json.dumps(_export({"r1": "nothing_found", "r2": None})))
    assert read_label_studio_export(export) == {"r1": "nothing_found"}


def test_a_note_or_a_cancelled_annotation_is_not_a_label(tmp_path: Path) -> None:
    note = {"from_name": "note", "value": {"text": ["slow model, I think"]}}
    label = {"from_name": "label", "value": {"choices": ["model_slow"]}}
    cancelled = {"was_cancelled": True, "result": [{**label, "value": {"choices": ["other"]}}]}
    task = {"data": {"request_id": "r1"}, "annotations": [cancelled, {"result": [note, label]}]}
    export = tmp_path / "export.json"
    export.write_text(json.dumps([task]))
    assert read_label_studio_export(export) == {"r1": "model_slow"}


def test_macro_f1_weighs_each_label_equally() -> None:
    truth = ["a", "a", "a", "b"]
    guess = ["a", "a", "a", "a"]  # always "a": right 3 times in 4, but never finds "b"
    assert macro_f1(truth, guess, ["a", "b", "c"]) == pytest.approx((85.714 + 0) / 2, abs=0.01)


def test_the_classifier_ships_only_ten_points_ahead() -> None:
    assert Verdict(runs=40, rule_macro_f1=80.0, classifier_macro_f1=90.0).classifier_ships
    assert not Verdict(runs=40, rule_macro_f1=80.0, classifier_macro_f1=89.9).classifier_ships
    truth = ["a", "b", "a", "b"]
    verdict = judge(truth, rule=["a", "b", "a", "a"], classifier=truth, labels=["a", "b"])
    assert verdict.margin == pytest.approx(100 - (80 + 200 / 3) / 2)


async def test_a_reply_that_isnt_a_label_is_asked_again() -> None:
    agent = build_agent(_replying("I think nothing was found", "nothing_found"))
    spend = Spend(cap_microusd=1_000_000)
    assert await classify(agent, _run(), spend, "gpt-5.4-mini") == "nothing_found"
    assert spend.calls == 1 and spend.spent_microusd > 0


async def test_no_call_starts_once_the_cap_is_reached() -> None:
    agent = build_agent(_replying("nothing_found"))
    with pytest.raises(SpendCapReachedError, match="AVA_CLASSIFIER_CAP_USD"):
        await classify(agent, _run(), Spend(cap_microusd=0), "gpt-5.4-mini")


def test_failed_runs_come_from_the_warehouse_facts_in_step_order() -> None:
    with duckdb.connect() as warehouse:
        warehouse.execute(
            "CREATE TABLE fct_requests AS SELECT * FROM (VALUES "
            f"('{FAILED_ID}'::uuid, 'ask', 'personal', 'failed'), "
            f"('{SUCCEEDED_ID}'::uuid, 'ask', 'personal', 'succeeded')) "
            "t(request_id, kind, context, status)"
        )
        warehouse.execute(
            "CREATE TABLE fct_steps AS SELECT * FROM (VALUES "
            f"(2, '{FAILED_ID}'::uuid, 'generate', 1, 'failed', 'timeout', 9000), "
            f"(1, '{FAILED_ID}'::uuid, 'gate', 1, 'succeeded', NULL, 2), "
            f"(3, '{SUCCEEDED_ID}'::uuid, 'gate', 1, 'succeeded', NULL, 2)) "
            "t(step_id, request_id, step_kind, attempt, status, error_type, latency_ms)"
        )
        runs = load_failed_runs(warehouse)
    assert [run.request_id[-1] for run in runs] == ["1"]
    assert [step.step_kind for step in runs[0].steps] == ["gate", "generate"]


async def test_only_labelled_runs_are_scored_and_the_report_holds_no_content() -> None:
    runs = [from_benchmark(_benchmark_run(f"r{n}", "empty_retrieval")) for n in range(3)]
    truth = {"r0": "nothing_found", "r1": "model_slow"}  # r2 is unlabelled
    agent = build_agent(_replying("nothing_found", "model_slow"))
    evaluation = await evaluate(runs, truth, agent, Spend(cap_microusd=1_000_000), "gpt-5.4-mini")
    text = report(evaluation, "gpt-5.4-mini")
    assert evaluation.verdict.runs == 2
    assert evaluation.verdict.classifier_macro_f1 == 100.0  # the rule calls r1 nothing_found
    assert evaluation.verdict.classifier_ships
    assert "r0" not in text and QUESTION not in text
    assert set(all_labels()) >= {"nothing_found", "model_slow", "other"}


def test_classify_eval_without_labels_says_how_to_make_them(tmp_path: Path) -> None:
    runs = tmp_path / "failed_runs.json"
    runs.write_text("[]")
    missing = tmp_path / "labels.json"
    arguments = ["classify-eval", "--labels", str(missing), "--runs", str(runs)]
    result = CliRunner().invoke(cli.app, arguments)
    assert (result.exit_code, "export them as JSON" in result.output) == (1, True)
