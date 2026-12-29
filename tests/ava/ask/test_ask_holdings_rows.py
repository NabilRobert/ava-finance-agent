"""Holdings questions the router takes (D64): code looks the rows up first, then one model
call with no tools writes the answer from them. Anything the router isn't sure of, a
holding the person doesn't have, a follow-up or an entry question, goes to the agent."""

import json
import uuid
from collections.abc import AsyncIterator, Callable

from pydantic_ai.messages import ModelMessage, ModelRequest, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from ava.ask.holdings import HoldingsWorth
from ava.ask.prompts import LANGUAGE_RULE, ROWS_HEADING, ROWS_RULE
from ava.ask.record import DoneEvent
from ava.ask.router import HoldingWord
from ava.ask.routes import is_held
from ava.metadata.vocabulary import HoldingKind

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.gold_person import GOLD_VALUE, grades_of, person_with_gold
from ...support.scripted_model import services_with

ToolsOffered = list[list[str]]  # the tools offered on each model call, call by call
# "quick one" is no word the holdings reader knows, so the rows call answers, not code (D155).
GOLD_QUESTION = "Quick one: how much is my gold worth?"
Answer = Callable[[list[ModelMessage]], str]


def recording_model(offered: ToolsOffered, answer: Answer) -> FunctionModel:
    """Answers at once, calling no tool, and notes which tools each call offered."""

    async def stream(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
        offered.append([tool.name for tool in info.function_tools])
        yield answer(messages)

    return FunctionModel(stream_function=stream)


def rows_in(messages: list[ModelMessage]) -> HoldingsWorth:
    """The rows code put under the question, as the model reads them."""
    [request] = [message for message in messages if isinstance(message, ModelRequest)]
    [prompt] = [part for part in request.parts if isinstance(part, UserPromptPart)]
    _question, rows = str(prompt.content).split(f"\n\n{ROWS_HEADING}\n")
    return json.loads(rows)


def quoting_the_rows(messages: list[ModelMessage]) -> str:
    [line] = rows_in(messages)["lines"]
    worth = f"Rp{line['value']:,}".replace(",", ".")
    return f"Your gold is worth {worth} [holding:{line['holding_id']}]"


async def _ask(
    databases: Databases, user_id: uuid.UUID, question: str, model: FunctionModel, **body: str
) -> DoneEvent:
    async with ava_client(databases.app, services_with(model)) as client:
        asked = {"user_id": str(user_id), "question": question, **body}
        response = await client.post("/v1/questions", json=asked, headers=headers())
    assert response.status_code == 200, response.text
    return json.loads(response.text.splitlines()[-1])


async def test_one_holding_s_worth_is_one_model_call_with_no_tools(databases: Databases) -> None:
    user_id = await person_with_gold(databases)
    offered: ToolsOffered = []

    await _ask(databases, user_id, GOLD_QUESTION, recording_model(offered, quoting_the_rows))

    assert offered == [[]]


async def test_the_answer_s_figure_comes_from_the_fetched_rows(databases: Databases) -> None:
    user_id = await person_with_gold(databases)
    model = recording_model([], quoting_the_rows)

    done = await _ask(databases, user_id, "emasku sekarang nilainya brp", model)

    assert f"Rp{GOLD_VALUE:,}".replace(",", ".") in done["answer"]
    assert done["is_grounded"] is True
    graded = await grades_of(databases, done["request_id"])
    assert graded["numbers_from_tools"] and graded["no_advice"]


async def test_a_figure_not_in_the_rows_fails_the_numbers_grade(databases: Databases) -> None:
    user_id = await person_with_gold(databases)

    def inventing(messages: list[ModelMessage]) -> str:
        [line] = rows_in(messages)["lines"]
        return f"Your gold is worth Rp99.999.999 [holding:{line['holding_id']}]"

    done = await _ask(databases, user_id, GOLD_QUESTION, recording_model([], inventing))

    assert (await grades_of(databases, done["request_id"]))["numbers_from_tools"] is False


async def test_the_rows_call_is_told_it_has_the_rows_and_no_tools(databases: Databases) -> None:
    user_id = await person_with_gold(databases)
    sent: list[str | None] = []

    async def stream(_messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
        sent.append(info.instructions)
        yield "Noted."

    await _ask(databases, user_id, GOLD_QUESTION, FunctionModel(stream_function=stream))

    [instructions] = sent
    assert instructions is not None
    assert instructions.endswith(f"{LANGUAGE_RULE.format(language='English')} {ROWS_RULE}")


async def test_the_holdings_list_and_what_is_owed_are_answered_from_rows(
    databases: Databases,
) -> None:
    user_id = await person_with_gold(databases)
    offered: ToolsOffered = []
    model = recording_model(offered, lambda messages: f"{rows_in(messages)['owed']}")

    await _ask(databases, user_id, "quick one: show me my holdings", model)
    await _ask(databases, user_id, "quick one: how much do I owe?", model)
    await _ask(databases, user_id, "quick one: what is my net worth?", model)

    assert offered == [[], [], []]


async def test_a_holding_the_person_does_not_have_goes_to_the_agent(databases: Databases) -> None:
    user_id = await person_with_gold(databases)
    offered: ToolsOffered = []

    await _ask(databases, user_id, "How much is my silver worth?", recording_model(offered, _noted))

    [tools] = offered
    assert "holdings_worth" in tools


async def test_a_holdings_question_with_assets_off_goes_to_the_agent(databases: Databases) -> None:
    user_id = await person_with_gold(databases, is_on=False)
    offered: ToolsOffered = []

    await _ask(databases, user_id, "How much is my gold worth?", recording_model(offered, _noted))

    [tools] = offered
    assert "holdings_worth" in tools


async def test_a_follow_up_goes_to_the_agent(databases: Databases) -> None:
    user_id = await person_with_gold(databases)
    offered: ToolsOffered = []
    model = recording_model(offered, _noted)

    await _ask(databases, user_id, "kopi bulan ini?", model, channel="web")
    await _ask(databases, user_id, "How much is my gold worth?", model, channel="web")

    assert "holdings_worth" in offered[1]


async def test_an_entry_question_goes_to_the_agent(databases: Databases) -> None:
    user_id = await person_with_gold(databases)
    offered: ToolsOffered = []
    question = "How much did I spend on coffee this month?"

    await _ask(databases, user_id, question, recording_model(offered, _noted))

    [tools] = offered
    assert "find_my_entries" in tools


def _noted(_messages: list[ModelMessage]) -> str:
    return "Noted."


def _line(kind: str, name: str) -> dict[str, object]:
    return {"kind": kind, "name": name, "side": "owned", "own_amount": "IDR 1"}


def test_a_holding_counts_by_its_kind_its_own_kind_s_name_or_a_word_of_its_name() -> None:
    assert is_held(HoldingWord("emas", HoldingKind.GOLD), [_line("gold", "Antam")])
    assert is_held(HoldingWord("saham", None), [_line("Saham", "BBCA")])
    assert is_held(HoldingWord("tabungan", HoldingKind.SAVINGS), [_line("other", "Tabungan BCA")])


def test_a_holding_the_person_does_not_have_is_not_held() -> None:
    assert not is_held(HoldingWord("silver", HoldingKind.SILVER), [_line("gold", "Antam")])
    assert not is_held(HoldingWord("stocks", None), [_line("Saham", "BBCA")])
