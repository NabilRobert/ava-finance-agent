"""What Ava remembers of the Ask thread when she answers (D37)."""

import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime

import httpx
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from sqlalchemy import func, select

from ava.ask.chat_memory import (
    JUDGE_MEMORY_TOKEN_BUDGET,
    MAX_JUDGED_QUESTION_CHARS,
    MEMORY_TOKEN_BUDGET,
    RememberedTurn,
    for_the_judge,
    within_budget,
)
from ava.content.cache_tables import answer_cache
from ava.content.tables import ledger_entries
from ava.metadata.tables import requests

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import found_entries, services_with, tool_results

MARCH = {"date_from": "2026-03-01", "date_to": "2026-03-31"}
Seen = list[list[ModelMessage]]


def citing_model(seen: Seen) -> FunctionModel:
    """Fetches March's entries, then answers citing them; records what it was sent."""

    async def stream(
        messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        results = tool_results(messages)
        if not results:
            yield {0: DeltaToolCall(name="find_my_entries", json_args=json.dumps(MARCH))}
            return
        seen.append(list(messages))
        entry_ids = [entry["entry_id"] for entry in found_entries(results)]
        yield "Rp350.000 " + " ".join(f"[entry:{entry_id}]" for entry_id in entry_ids)

    return FunctionModel(stream_function=stream)


def plain_model(seen: Seen) -> FunctionModel:
    async def stream(messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        seen.append(list(messages))
        yield "Belum ada catatan."

    return FunctionModel(stream_function=stream)


def earlier_turns(messages: list[ModelMessage]) -> list[str]:
    """What the model was sent before this question: the earlier prompts and answers."""
    parts = [part for message in messages for part in message.parts]
    prompts = [index for index, part in enumerate(parts) if isinstance(part, UserPromptPart)]
    before_this_question = parts[: prompts[-1]]
    return [
        str(part.content)
        for part in before_this_question
        if isinstance(part, UserPromptPart | TextPart)
    ]


async def _add_entry(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name="Internet",
                amount_minor=350000,
                currency="IDR",
                occurred_on=date(2026, 3, 12),
            )
        )


async def _ask(client: httpx.AsyncClient, user_id: uuid.UUID, question: str, channel: str) -> None:
    body = {"user_id": str(user_id), "question": question, "channel": channel}
    response = await client.post("/v1/questions", json=body, headers=headers())
    assert response.status_code == 200


async def test_a_follow_up_is_sent_with_the_earlier_turns_dated_and_without_citations(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    await _add_entry(databases, user_id)
    seen: Seen = []
    async with ava_client(databases.app, services_with(citing_model(seen))) as client:
        await _ask(client, user_id, "internet sebelum april?", "telegram")
        await _ask(client, user_id, "dan bulan lalu?", "web")
    today = datetime.now(UTC).date()
    assert earlier_turns(seen[1]) == [f"[{today}] internet sebelum april?", "Rp350.000"]
    assert isinstance(seen[1][1], ModelResponse)


async def test_a_new_topic_starts_memory_afresh(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    seen: Seen = []
    async with ava_client(databases.app, services_with(plain_model(seen))) as client:
        await _ask(client, user_id, "kopi bulan ini?", "web")
        topic = {"user_id": str(user_id), "channel": "telegram"}
        assert (await client.post("/v1/chat/topics", json=topic, headers=headers())).is_success
        await _ask(client, user_id, "teh bulan ini?", "web")
    assert earlier_turns(seen[1]) == []


async def test_a_question_without_a_channel_is_sent_no_earlier_turns(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    seen: Seen = []
    async with ava_client(databases.app, services_with(plain_model(seen))) as client:
        await _ask(client, user_id, "kopi bulan ini?", "web")
        one_shot = {"user_id": str(user_id), "question": "teh bulan ini?"}
        await client.post("/v1/questions", json=one_shot, headers=headers())
    assert earlier_turns(seen[1]) == []


async def test_an_entry_message_is_not_remembered(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    seen: Seen = []
    async with ava_client(databases.app, services_with(plain_model(seen))) as client:
        draft = {"user_id": str(user_id), "text": "kopi 25rb", "channel": "web"}
        await client.post("/v1/entries/drafts", json=draft, headers=headers())
        await _ask(client, user_id, "kopi bulan ini?", "web")
    assert earlier_turns(seen[0]) == []


async def test_a_question_with_earlier_turns_skips_the_answer_cache_both_ways(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    seen: Seen = []
    async with ava_client(databases.app, services_with(plain_model(seen))) as client:
        await _ask(client, user_id, "kopi bulan ini?", "web")  # nothing remembered: cached
        await _ask(client, user_id, "kopi bulan ini?", "web")  # remembers the first
    async with databases.owner.connect() as connection:
        hits = (await connection.scalars(select(requests.c.cache_hit))).all()
        kept = await connection.scalar(select(func.count()).select_from(answer_cache))
    assert (len(seen), hits, kept) == (2, [False, False], 1)


def _turn(words: int) -> RememberedTurn:
    return RememberedTurn(date(2026, 12, 6), "kata " * words, "")


def test_memory_keeps_the_newest_turns_that_fit_the_token_budget() -> None:
    # 1,000 words is about 1,300 tokens, so three fit in 4,000 and the oldest two don't.
    newest_first = [_turn(1000) for _ in range(5)]
    kept = within_budget(newest_first)
    assert len(kept) == 3
    assert kept == list(reversed(newest_first[:3]))
    assert MEMORY_TOKEN_BUDGET == 4_000


def test_the_judge_reads_a_follow_up_with_its_earlier_turns() -> None:
    earlier = [RememberedTurn(date(2026, 12, 5), "kopi bulan ini?", "Rp57.000.")]
    judged = for_the_judge(earlier, "dan bulan lalu?")
    assert "[2026-12-05] Q: kopi bulan ini?\nA: Rp57.000." in judged
    assert judged.endswith("Now asked: dan bulan lalu?")
    assert for_the_judge([], "dan bulan lalu?") == "dan bulan lalu?"


# 1,050 characters with no spaces, a token each: a little over 1,000 tokens a turn. At 980
# it passed only while "。" counted twice, as a word and a character (bug 127).
JAPANESE_TURN = "今日の支出を確認したいです。" * 75


def test_memory_counts_japanese_about_a_token_a_character() -> None:
    newest_first = [RememberedTurn(date(2026, 12, 5), JAPANESE_TURN, "はい。") for _ in range(10)]
    assert len(within_budget(newest_first)) == 3  # about 1,000 tokens each, not one word


def test_the_judge_reads_a_long_question_cut_short() -> None:
    judged = for_the_judge([], "プロンプト" * 1_000)
    assert len(judged) == MAX_JUDGED_QUESTION_CHARS + len("…")


def test_the_judge_reads_only_the_newest_turns_its_smaller_budget_holds() -> None:
    newest = RememberedTurn(date(2026, 12, 6), "dan bulan lalu?", "Rp41.000.")
    oldest_first = [RememberedTurn(date(2026, 12, 5), JAPANESE_TURN, "はい。"), newest]
    judged = for_the_judge(oldest_first, "dan minggu ini?")
    assert "dan bulan lalu?" in judged
    assert JAPANESE_TURN not in judged
    assert JUDGE_MEMORY_TOKEN_BUDGET < MEMORY_TOKEN_BUDGET
