"""Reading a message with the person's own kinds (bot/own_kinds.py: kinds_for_reading, bug 122).
Someone with assets off makes no kinds call, and the bot keeps only Yosan's list itself, never
a refusal, so their own kind reads in a message as soon as assets are on again."""

import httpx

from ava.metadata.vocabulary import HoldingSide
from ava_client import AvaClient
from bot.own_kinds import kinds_for_reading
from bot.people import BotContext

from ..conftest import Databases
from ..support.ava_client import CALLER_KEY, ava_client, headers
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
        context = BotContext(AvaClient(http, CALLER_KEY), None)
        assert await kinds_for_reading(context, user_id) == ()
    assert statuses == []


async def test_own_kinds_read_as_soon_as_assets_are_on_again(databases: Databases) -> None:
    async with ava_client(databases.app) as http:
        user_id = await person_with_assets(databases, http)
        await add_kind(http, user_id)
        switch = f"/v1/people/{user_id}/assets"
        await http.post(switch, json={**SWITCH_ON, "is_on": False}, headers=headers())
        context = BotContext(AvaClient(http, CALLER_KEY), None)
        while_off = await kinds_for_reading(context, str(user_id))
        await http.post(switch, json=SWITCH_ON, headers=headers())
        after_on = await kinds_for_reading(context, str(user_id))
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
        context = BotContext(AvaClient(http, CALLER_KEY), None)
        refused = await kinds_for_reading(context, "person")
        listed = await kinds_for_reading(context, "person")
    assert (refused, listed) == ((), (("Saham", HoldingSide.OWNED),))
    assert statuses == [403, 200]
