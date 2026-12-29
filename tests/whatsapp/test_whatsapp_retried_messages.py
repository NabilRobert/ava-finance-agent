"""A message WAHA sends again after a 500 (bug hunt 113, finding 1), end to end: its Ava
requests carry the message's own key, so the retry gets the first draft or answer back and
neither the categoriser nor the model runs twice."""

from collections.abc import Iterator
from dataclasses import replace

import pytest
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel

from ava_client.whatsapp import WhatsApp
from bot.asset_lines import EN

from ..conftest import Databases
from ..support import whatsapp_talk
from ..support.category_client import FakeCategoriser
from ..support.scripted_model import services_with
from ..support.whatsapp_assets import drafted_holdings, someone_with_assets
from ..support.whatsapp_fixtures import new_message_id, text_event
from ..support.whatsapp_people import connected_person

QUESTION = "berapa pengeluaranku buat kopi bulan ini?"
ANSWER = "Pengeluaranmu bulan ini belum ada."


class Counted:
    def __init__(self) -> None:
        self.model_calls = 0
        self.categoriser = FakeCategoriser()


@pytest.fixture
def counted(monkeypatch: pytest.MonkeyPatch) -> Counted:
    counts = Counted()

    async def stream(_messages: list[ModelMessage], _info: AgentInfo):
        counts.model_calls += 1
        yield ANSWER

    def services(_model: FunctionModel | None):
        model = FunctionModel(stream_function=stream)
        return replace(services_with(model), categoriser=counts.categoriser)

    monkeypatch.setattr(whatsapp_talk, "services_with", services)
    return counts


@pytest.fixture
def summary_fails_once(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Something unexpected after the answer fails once, so the webhook answers 500 and WAHA
    retries. A failed lookup of the summary no longer does (bug 200): it is left out."""
    real = WhatsApp.first_summary
    failures = [RuntimeError("unexpected")]

    async def failing_once(self: WhatsApp, user_id: str) -> object:
        if failures:
            raise failures.pop()
        return await real(self, user_id)

    monkeypatch.setattr(WhatsApp, "first_summary", failing_once)
    yield


@pytest.mark.usefixtures("summary_fails_once")
async def test_a_question_retried_after_a_late_failure_runs_the_model_once(
    databases: Databases, counted: Counted
) -> None:
    _, lid = await connected_person(databases.app)
    event = text_event(lid, QUESTION, message_id=new_message_id())
    async with whatsapp_talk.talk(databases.app) as chat:
        first = await chat.post(event)
        heard = await chat.send(event)
    assert first.status_code == 500
    assert counted.model_calls == 1
    assert any(ANSWER in text for text in heard)


@pytest.mark.usefixtures("summary_fails_once")
async def test_an_entry_retried_after_a_late_failure_is_categorised_once(
    databases: Databases, counted: Counted
) -> None:
    _, lid = await connected_person(databases.app)
    event = text_event(lid, "zxqv 20rb", message_id=new_message_id())
    async with whatsapp_talk.talk(databases.app) as chat:
        first = await chat.post(event)
        heard = await chat.send(event)
    assert first.status_code == 500
    assert counted.categoriser.asked == ["zxqv"]
    assert heard  # the first draft's card


@pytest.mark.usefixtures("summary_fails_once")
async def test_a_holding_retried_after_a_late_failure_is_not_said_to_replace_itself(
    databases: Databases,
) -> None:
    event_id = new_message_id()
    async with whatsapp_talk.talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        event = text_event(lid, "tabungan bca 15jt", message_id=event_id)
        first = await chat.post(event)
        heard = await chat.send(event)
    assert first.status_code == 500
    assert heard[-1].startswith(f"*{EN.save_question}*")
    assert len(await drafted_holdings(databases, user_id)) == 1
