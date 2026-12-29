"""The kind line carried with a draft (D156), for the web's Ask, which shows it above the
draft. A message that is an entry never reaches Ask, so the draft route says it instead: the
bots work it out from the same words themselves (bot/answers.py, whatsapp/plain_message.py).
Nothing of it is stored: the thread keeps the entry exchange as ever.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncEngine

from ava.ask.kind_line import kind_line_for, kind_line_text
from ava.request.owners import question_language

# Answers Ask gives instead, or that show no draft: no entry, a refusal, a failure.
NO_DRAFT_STATUSES = frozenset({"not_an_entry", "refused", "failed"})


async def with_kind_line(
    engine: AsyncEngine, asker: uuid.UUID, text: str, result: dict[str, object]
) -> dict[str, object]:
    """The draft route's answer to `text` from `asker`, with `kind_line` added when its words
    call for one."""
    if kind_line_for(text) is None or result.get("status") in NO_DRAFT_STATUSES:
        return result
    async with engine.connect() as connection:
        language = await question_language(connection, asker, text)
    return {**result, "kind_line": kind_line_text(text, language)}
