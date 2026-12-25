"""`ava whatsapp-rekey-numbers` (bug 125): moves the rows still keyed by number onto the LID
WAHA names, only when no other account has that chat, and says nothing but counts."""

import json
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from typer.testing import CliRunner

from ava import cli
from ava.settings import AvaSettings
from ava.whatsapp.rekey import LidLookup, RekeyOutcome, rekey_numbers, waha_lid_lookup

from ..conftest import Databases
from ..support.whatsapp_people import connect_directly, ready_person, whatsapp_id_of

PHONE = "628990000088"  # placeholder numbers, as elsewhere in the tests
NUMBER_ID = f"{PHONE}@c.us"
LID = "444000222@lid"
WAHA_URL = "http://waha.test"
WAHA_KEY = "test-waha-key"


def _waha_knows(pairs: dict[str, str]) -> LidLookup:
    async def lid_for(phone: str) -> str | None:
        return pairs.get(phone)

    return lid_for


async def _waha_down(_phone: str) -> str | None:
    raise httpx.ConnectError("WAHA is down")


async def _rekey(
    engine: AsyncEngine, lookup: LidLookup, is_confirmed: bool
) -> Counter[RekeyOutcome]:
    async with engine.begin() as connection:
        return await rekey_numbers(connection, lookup, is_confirmed)


async def _by_number(engine: AsyncEngine, telegram_user_id: int = 1) -> uuid.UUID:
    person = await ready_person(engine, telegram_user_id=telegram_user_id)
    await connect_directly(engine, person, NUMBER_ID, phone=PHONE)
    return person


async def test_a_dry_run_counts_the_row_waha_confirms_and_moves_nothing(
    databases: Databases,
) -> None:
    person = await _by_number(databases.app)
    outcomes = await _rekey(databases.app, _waha_knows({PHONE: LID}), is_confirmed=False)
    assert outcomes == Counter({RekeyOutcome.REKEYED: 1})
    assert await whatsapp_id_of(databases.app, person) == NUMBER_ID


async def test_with_yes_a_row_waha_confirms_moves_onto_its_lid(databases: Databases) -> None:
    person = await _by_number(databases.app)
    await _rekey(databases.app, _waha_knows({PHONE: LID}), is_confirmed=True)
    assert await whatsapp_id_of(databases.app, person) == LID


async def test_a_number_waha_pairs_with_no_lid_is_left(databases: Databases) -> None:
    person = await _by_number(databases.app)
    outcomes = await _rekey(databases.app, _waha_knows({}), is_confirmed=True)
    assert outcomes == Counter({RekeyOutcome.NO_LID: 1})
    assert await whatsapp_id_of(databases.app, person) == NUMBER_ID


async def test_a_lid_already_on_another_account_is_left(databases: Databases) -> None:
    person = await _by_number(databases.app)
    other = await ready_person(databases.app, telegram_user_id=2, username="tamu")
    await connect_directly(databases.app, other, LID, phone="628990000099")
    outcomes = await _rekey(databases.app, _waha_knows({PHONE: LID}), is_confirmed=True)
    assert outcomes == Counter({RekeyOutcome.TAKEN: 1})
    assert await whatsapp_id_of(databases.app, person) == NUMBER_ID


async def test_a_number_now_on_another_accounts_lid_is_left(databases: Databases) -> None:
    """The number has moved on: someone else connected it from their LID already."""
    person = await _by_number(databases.app)
    other = await ready_person(databases.app, telegram_user_id=2, username="tamu")
    await connect_directly(databases.app, other, "333000111@lid", phone=PHONE)
    outcomes = await _rekey(databases.app, _waha_knows({PHONE: LID}), is_confirmed=True)
    assert outcomes == Counter({RekeyOutcome.TAKEN: 1})
    assert await whatsapp_id_of(databases.app, person) == NUMBER_ID


async def test_waha_down_leaves_the_row_and_counts_it(databases: Databases) -> None:
    person = await _by_number(databases.app)
    outcomes = await _rekey(databases.app, _waha_down, is_confirmed=True)
    assert outcomes == Counter({RekeyOutcome.LOOKUP_FAILED: 1})
    assert await whatsapp_id_of(databases.app, person) == NUMBER_ID


async def test_a_row_already_on_a_lid_is_not_looked_at(databases: Databases) -> None:
    person = await ready_person(databases.app)
    await connect_directly(databases.app, person, LID, phone=PHONE)
    assert await _rekey(databases.app, _waha_down, is_confirmed=True) == Counter()


def _waha(answer: httpx.Response, seen: list[httpx.Request]) -> httpx.AsyncClient:
    def reply(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer

    return httpx.AsyncClient(transport=httpx.MockTransport(reply))


@pytest.mark.parametrize(
    ("answer", "lid"),
    [
        (httpx.Response(200, json={"lid": LID, "pn": f"{PHONE}@c.us"}), LID),
        (httpx.Response(404), None),
        (httpx.Response(200, json={"lid": ""}), None),
    ],
)
async def test_the_waha_lookup_reads_the_lid_it_pairs_with_the_number(
    answer: httpx.Response, lid: str | None
) -> None:
    seen: list[httpx.Request] = []
    async with _waha(answer, seen) as client:
        assert await waha_lid_lookup(client, WAHA_URL, WAHA_KEY, "default")(PHONE) == lid
    [request] = seen
    assert request.url.path == f"/api/default/lids/pn/{PHONE}"
    assert request.headers["X-Api-Key"] == WAHA_KEY
    assert WAHA_KEY not in str(request.url)  # never in a URL, which can reach a log


async def test_the_waha_lookup_raises_when_waha_fails() -> None:
    async with _waha(httpx.Response(500), []) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await waha_lid_lookup(client, WAHA_URL, WAHA_KEY, "default")(PHONE)


def test_the_command_prints_counts_only_and_moves_nothing_without_yes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[bool] = []

    async def counted(
        _connection: AsyncConnection, _lookup: LidLookup, is_confirmed: bool
    ) -> Counter[RekeyOutcome]:
        asked.append(is_confirmed)
        return Counter({RekeyOutcome.REKEYED: 2, RekeyOutcome.NO_LID: 1})

    async def without_a_database[T](
        _settings: AvaSettings, work: Callable[[AsyncConnection], Awaitable[T]]
    ) -> T:
        # No connection: the replaced rekey_numbers never touches one.
        return await work(None)  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(cli, "rekey_numbers", counted)
    monkeypatch.setattr(cli, "_with_connection", without_a_database)
    result = CliRunner().invoke(cli.app, ["whatsapp-rekey-numbers"], env={"WAHA_API_KEY": WAHA_KEY})
    assert result.exit_code == 0 and asked == [False]
    lines = result.output.splitlines()
    assert lines[: len(RekeyOutcome)] == [
        "rekeyed: 2",
        "no_lid: 1",
        "taken: 0",
        "lookup_failed: 0",
    ]
    assert "dry run" in lines[-1]
    assert WAHA_KEY not in result.output and json.dumps(PHONE) not in result.output
