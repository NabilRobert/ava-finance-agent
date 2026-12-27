"""The rating line (D128) beside the sheet's replies (D120): a "sheet" reply is no answer, so
it never carries the line, and a lost-sheet notice and the line share a reply."""

from collections.abc import AsyncIterator

from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel

from whatsapp.rating_line import RATING_LINES
from whatsapp.sheet_lines import SHEET_LINES

from ..conftest import Databases
from ..support.whatsapp_sheet import sheet_chat

QUESTION = "berapa pengeluaranku buat kopi bulan ini?"  # code doesn't read "kopi" (D125)
ANSWER = "Pengeluaranmu bulan ini belum ada."
LINE = RATING_LINES["id"]
LOST = SHEET_LINES["id"].lost_not_found


def _answering() -> FunctionModel:
    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        yield ANSWER

    return FunctionModel(stream_function=stream)


async def test_a_sheet_reply_never_ends_with_the_rating_line(databases: Databases) -> None:
    async with sheet_chat(databases, model=_answering()) as owner:
        await owner.connect_sheet()
        sheet_reply = await owner.say("sheet")
        answer = await owner.say(QUESTION)  # the day's line is still unused
    assert [message for message in sheet_reply if LINE in message] == []
    assert answer[-1].endswith(LINE)


async def test_a_lost_sheet_notice_and_the_rating_line_share_a_reply(
    databases: Databases,
) -> None:
    async with sheet_chat(databases, model=_answering()) as owner:
        await owner.connect_sheet()
        await owner.lose_sheet()
        reply = await owner.say(QUESTION)
    assert any(LOST in message for message in reply)
    assert any(message.endswith(f"{ANSWER}\n\n{LINE}") for message in reply)
