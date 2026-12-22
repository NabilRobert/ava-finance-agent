"""What Ava remembers of a thread when she answers (D37).

Everything since the last "Topik baru" marker, newest kept first, up to about 4,000
tokens. Only questions and their answers: entry messages are left out, since the tools
see the entries anyway. Each turn carries the day it was asked, so an old "bulan ini"
isn't read as today's, and earlier answers lose their `[entry:…]` citations, so Ava has
to fetch an entry again before she can cite it (the grounding check only counts entries
fetched in this request).

A question with something remembered skips the answer cache both ways (src/ava/ask/answer.py):
"dan bulan lalu?" means something different in every thread.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from pydantic import JsonValue
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart, UserPromptPart
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.chat import Thread, in_thread, open_body, person_key, scope_to_thread
from ava.ask.grounding import CITATION
from ava.content.chat_tables import ChatKind, chat_messages
from ava.content.tables import users
from ava.limits.pricing import estimate_tokens

MEMORY_TOKEN_BUDGET = 4_000  # D37: about $0.003 a question at most, under the $3 cap
MAX_ROWS_OPENED = 100  # 4,000 tokens is far fewer exchanges; this bounds the decrypting


@dataclass(frozen=True)
class RememberedTurn:
    asked_on: date
    question: str
    answer: str  # as the person saw it, without citations


def without_citations(answer: str) -> str:
    return " ".join(CITATION.sub("", answer).split())


def _tokens(turn: RememberedTurn) -> int:
    return estimate_tokens(turn.question) + estimate_tokens(turn.answer)


async def _zone(connection: AsyncConnection, user_id: uuid.UUID) -> ZoneInfo:
    zone = await connection.scalar(select(users.c.time_zone).where(users.c.user_id == user_id))
    return ZoneInfo(zone or "UTC")


async def remembered_turns(
    connection: AsyncConnection, master_key: bytes, thread: Thread
) -> list[RememberedTurn]:
    """The thread's questions and answers since the last topic marker, oldest first."""
    await scope_to_thread(connection, thread)
    last_topic = (
        select(func.max(chat_messages.c.created_at))
        .where(*in_thread(thread), chat_messages.c.kind == ChatKind.TOPIC)
        .scalar_subquery()
    )
    rows = (
        await connection.execute(
            select(
                chat_messages.c.message_id,
                chat_messages.c.sealed_body,
                chat_messages.c.created_at,
            )
            .where(
                *in_thread(thread),
                chat_messages.c.kind == ChatKind.QUESTION,
                or_(last_topic.is_(None), chat_messages.c.created_at > last_topic),
            )
            .order_by(chat_messages.c.created_at.desc())
            .limit(MAX_ROWS_OPENED)
        )
    ).all()
    if not rows:
        return []
    key = await person_key(connection, master_key, thread.user_id)
    zone = await _zone(connection, thread.user_id)
    return within_budget(
        [
            _turn(open_body(key, row.message_id, row.sealed_body), row.created_at, zone)
            for row in rows
        ]
    )


def _turn(body: dict[str, JsonValue], created_at: datetime, zone: ZoneInfo) -> RememberedTurn:
    asked_on = created_at.astimezone(zone).date()
    return RememberedTurn(asked_on, str(body["text"]), without_citations(str(body["answer"])))


def within_budget(newest_first: list[RememberedTurn]) -> list[RememberedTurn]:
    kept: list[RememberedTurn] = []
    spent = 0
    for turn in newest_first:
        spent += _tokens(turn)
        if spent > MEMORY_TOKEN_BUDGET:
            break
        kept.append(turn)
    return list(reversed(kept))


def as_message_history(turns: Sequence[RememberedTurn]) -> list[ModelMessage]:
    """The turns as the model's earlier conversation, each question dated."""
    history: list[ModelMessage] = []
    for turn in turns:
        history.append(ModelRequest(parts=[UserPromptPart(f"[{turn.asked_on}] {turn.question}")]))
        history.append(ModelResponse(parts=[TextPart(turn.answer)]))
    return history


def for_the_judge(turns: Sequence[RememberedTurn], question: str) -> str:
    """The question as the judge reads it: with the earlier turns in front, when there are any."""
    if not turns:
        return question
    earlier = "\n".join(f"[{turn.asked_on}] Q: {turn.question}\nA: {turn.answer}" for turn in turns)
    return f"Earlier in this conversation:\n{earlier}\n\nNow asked: {question}"
