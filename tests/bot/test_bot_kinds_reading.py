"""Reading a message with the person's own kinds (bot/holding_answers.py, bug 122).
Someone with assets off makes no kinds call, and the bot keeps only Yosan's list itself, never
a refusal or a failed call, so their own kind reads in a message as soon as assets are on
again, and a timeout still lets the message become an entry."""

from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest

from ava.metadata.vocabulary import HoldingSide
from ava_client import AvaClient
from ava_client.holdings import Holdings
from bot.holding_answers import kinds_for_reading
from bot.known_kinds import KnownKinds

from ..conftest import Databases
from ..support.ava_client import CALLER_KEY, ava_client, headers
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.holding_api import SWITCH_ON, add_kind, person_with_assets

KINDS_PATH_END = "/holdings/kinds"
SAHAM_KIND = (("Saham Indonesia", HoldingSide.OWNED),)  # holding_api.SAHAM, as tidied


def _kinds_calls(http: httpx.AsyncClient) -> list[int]:
    """The status of every kinds call made through `http` from now on."""
    statuses: list[int] = []

    async def note(response: httpx.Response) -> None:
        if response.request.url.path.endswith(KINDS_PATH_END):
            statuses.append(response.status_code)

    http.event_hooks["response"].append(note)
    return statuses


async def test_an_assets_off_message_makes_no_kinds_call(databases: Databases) -> None:
    async with ava_client(databases.app) as http:
        user_id = str(await person_with_assets(databases, http, is_on=False))
        statuses = _kinds_calls(http)
        client = AvaClient(http, CALLER_KEY, "telegram")
        kept: dict[str, KnownKinds] = {}
        assert await kinds_for_reading(client, kept, user_id) == ()
    assert statuses == []


async def test_own_kinds_read_as_soon_as_assets_are_on_again(databases: Databases) -> None:
    async with ava_client(databases.app) as http:
        user_id = await person_with_assets(databases, http)
        await add_kind(http, user_id)
        switch = f"/v1/people/{user_id}/assets"
        await http.post(switch, json={**SWITCH_ON, "is_on": False}, headers=headers())
        client = AvaClient(http, CALLER_KEY, "telegram")
        kept: dict[str, KnownKinds] = {}
        while_off = await kinds_for_reading(client, kept, str(user_id))
        await http.post(switch, json=SWITCH_ON, headers=headers())
        after_on = await kinds_for_reading(client, kept, str(user_id))
    assert (while_off, after_on) == ((), SAHAM_KIND)


def _yosan_refusing_kinds_once() -> httpx.MockTransport:
    """Assets on; the first kinds call is refused, the next lists one kind."""
    kinds_answers = [
        httpx.Response(403, json={"status": "refused", "reason": "assets_off"}),
        httpx.Response(200, json={"custom": [{"name": "Saham", "side": "owned"}]}),
    ]

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(KINDS_PATH_END):
            return kinds_answers.pop(0)
        return httpx.Response(200, json={"is_on": True})

    return httpx.MockTransport(answer)


async def test_after_a_refusal_the_next_reading_asks_yosan_again() -> None:
    transport = _yosan_refusing_kinds_once()
    async with httpx.AsyncClient(transport=transport, base_url="http://ava") as http:
        statuses = _kinds_calls(http)
        client = AvaClient(http, CALLER_KEY, "telegram")
        kept: dict[str, KnownKinds] = {}
        refused = await kinds_for_reading(client, kept, "person")
        listed = await kinds_for_reading(client, kept, "person")
    assert (refused, listed) == ((), (("Saham", HoldingSide.OWNED),))
    assert statuses == [403, 200]


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def test_a_timed_out_assets_check_still_makes_the_entry_and_the_next_asks_again(
    talk: Conversation, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []
    really_is_on = Holdings.is_on

    async def times_out_once(self: Holdings, user_id: str) -> bool:
        asked.append(user_id)
        if len(asked) == 1:
            raise httpx.ReadTimeout("Yosan took too long")
        return await really_is_on(self, user_id)

    monkeypatch.setattr(Holdings, "is_on", times_out_once)
    await talk.person.say("kopi 25rb")
    is_entry_draft = any(data.startswith("save:") for data in last_buttons(talk.session))
    await talk.person.say("teh 10rb")
    assert is_entry_draft  # the entry's own ✅
    assert len(asked) == 2  # nothing was kept from the timeout
