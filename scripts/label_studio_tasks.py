"""Label Studio tasks for Arthur's eval set: the benchmark's failed runs, with agent drafts (D3).

Reads data/benchmark/failed_runs.json (written by bench_ava.py) and writes
data/label-studio/tasks.json, ready to import into a project set up with
ops/label-studio/config.xml. Phase 3's rule: the first 10 runs come without a draft, the rest
with one, so comparing the two shows whether drafts nudge the labels. Drafts come from
qwen3.5:4b on the local Ollama, $0; a run whose draft fails is left without one.

    uv run python scripts/label_studio_tasks.py
"""

import asyncio
import csv
import json
import os
from pathlib import Path

import typer
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
from pydantic_ai.providers.openai import OpenAIProvider

from pipeline.classifier.labels import LabelStudioPrediction, LabelStudioResult, LabelStudioTask
from pipeline.classifier.runs import BenchmarkRun

FAILED_RUNS = Path("data/benchmark/failed_runs.json")
TASKS = Path("data/label-studio/tasks.json")
RULE_LABELS = Path("transform/seeds/rule_labels.csv")
MAX_RUNS = 50  # phase 3: 40-50 failed runs
UNDRAFTED = 10  # phase 3: the first 10 are labelled without drafts
DRAFT_MODEL = "qwen3.5:4b"
OLLAMA_URL = "http://127.0.0.1:11434/v1"
OTHER = "other"
INSTRUCTIONS = (
    "You label why one run of a finance assistant failed. Pick the single best label from the "
    "list, judging by the failed step and its error type first, then the question."
)


def labels() -> list[str]:
    with RULE_LABELS.open(newline="") as rules:
        return [row["rule_label"] for row in csv.DictReader(rules)] + [OTHER]


def summary(run: BenchmarkRun) -> str:
    """What Arthur reads: the synthetic question, then each step and how it ended."""
    lines = [
        f"Question ({run['context']}, {run['question_kind']}): {run['question']}",
        "",
        "Steps:",
    ]
    for step in run["steps"]:
        ending = "ok" if step["status"] == "succeeded" else f"FAILED: {step['error_type']}"
        lines.append(
            f"- {step['step_kind']} (attempt {step['attempt']}): {ending}, {step['latency_ms']} ms"
        )
    return "\n".join(lines)


def draft_agent() -> Agent[None, str]:
    model = OpenAIChatModel(
        DRAFT_MODEL,
        provider=OpenAIProvider(base_url=OLLAMA_URL, api_key="not-needed"),
        settings=OpenAIChatModelSettings(openai_reasoning_effort="none"),
    )
    instructions = f"{INSTRUCTIONS} Labels: {', '.join(labels())}. Reply with the label only."
    return Agent(model, output_type=str, instructions=instructions)


def _prediction(label: str) -> LabelStudioPrediction:
    result: LabelStudioResult = {
        "from_name": "label",
        "to_name": "run",
        "type": "choices",
        "value": {"choices": [label]},
    }
    return {"model_version": f"{DRAFT_MODEL} draft", "result": [result]}


async def _draft(agent: Agent[None, str], text: str) -> str | None:
    """A label from the list, or None: a missing draft is fine, Arthur labels it anyway."""
    try:
        label = (await agent.run(text)).output.strip().strip(".`'\"")
    except Exception as error:
        typer.echo(f"no draft for one run ({type(error).__name__})", err=True)
        return None
    return label if label in labels() else None


async def build_tasks(runs: list[BenchmarkRun]) -> list[LabelStudioTask]:
    agent = draft_agent()
    tasks: list[LabelStudioTask] = []
    for index, run in enumerate(runs[:MAX_RUNS]):
        text = summary(run)
        task: LabelStudioTask = {"data": {"request_id": run["request_id"], "summary": text}}
        label = await _draft(agent, text) if index >= UNDRAFTED else None
        if label is not None:
            task["predictions"] = [_prediction(label)]
        tasks.append(task)
    return tasks


def main() -> None:
    runs: list[BenchmarkRun] = json.loads(FAILED_RUNS.read_text())
    tasks = asyncio.run(build_tasks(runs))
    TASKS.parent.mkdir(parents=True, exist_ok=True)
    TASKS.write_text(json.dumps(tasks, indent=1))
    drafted = sum("predictions" in task for task in tasks)
    typer.echo(f"{len(tasks)} tasks ({drafted} with a draft) in {TASKS}")


if __name__ == "__main__":
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
    typer.run(main)
