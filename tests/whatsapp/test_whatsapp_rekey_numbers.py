"""The re-key behind `ava whatsapp-rekey-numbers` and the service's startup run (bug 125):
moves the rows still keyed by number onto the LID WAHA names, only when no other account has
that chat, leaves and flags a row whose number is another account's (bug hunt 118), reads
WAHA's answers one way for both, and says nothing but counts and Yosan ids."""

import asyncio
import json
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from typer.testing import CliRunner

from ava import cli
from ava.api import whatsapp_rekey
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.settings import AvaSettings
from ava.whatsapp.number_rows import BlockedRow
from ava.whatsapp.rekey import (
    LidLookup,
    RekeyOutcome,
    RekeyResult,
    number_phones,
    rekey_known_lids,
    rekey_numbers,
    waha_lid_lookup,
)
from ava.whatsapp.waha_lids import UnreadableLookupError

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.whatsapp_people import connect_directly, ready_person, whatsapp_id_of
from ..support.whatsapp_talk import talk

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
        return (await rekey_numbers(connection, lookup, is_confirmed)).outcomes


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


async def test_a_row_whose_lid_is_another_accounts_is_left_and_counted_taken(
    databases: Databases,
) -> None:
    """It can't move onto a chat that is someone else's, and is never dropped: it may be a
    person whose LID reached Yosan before its phone did (bug hunt 118)."""
    person = await _by_number(databases.app)
    other = await ready_person(databases.app, telegram_user_id=2, username="tamu")
    await connect_directly(databases.app, other, LID, phone="628990000099")
    outcomes = await _rekey(databases.app, _waha_knows({PHONE: LID}), is_confirmed=True)
    assert outcomes == Counter({RekeyOutcome.TAKEN: 1})
    assert await whatsapp_id_of(databases.app, person) == NUMBER_ID
    assert await whatsapp_id_of(databases.app, other) == LID


async def test_a_row_whose_number_is_on_another_accounts_lid_is_left(
    databases: Databases,
) -> None:
    """The number has moved on: someone else connected it from their LID already."""
    person = await _by_number(databases.app)
    other = await ready_person(databases.app, telegram_user_id=2, username="tamu")
    await connect_directly(databases.app, other, "333000111@lid", phone=PHONE)
    outcomes = await _rekey(databases.app, _waha_knows({PHONE: LID}), is_confirmed=True)
    assert outcomes == Counter({RekeyOutcome.TAKEN: 1})
    assert await whatsapp_id_of(databases.app, person) == NUMBER_ID


async def _startup_rekey(
    engine: AsyncEngine, lids: dict[str, str | None]
) -> tuple[RekeyResult, list[BlockedRow]]:
    async with engine.begin() as connection:
        return await rekey_known_lids(connection, lids, [], datetime.now(UTC))


async def _forget_asked(engine: AsyncEngine) -> None:
    """As if a day has passed: every row is due a lookup again."""
    async with engine.begin() as connection:
        await connection.execute(update(whatsapp_accounts).values(lid_asked_at=None))


async def test_a_blocked_row_is_logged_with_both_yosan_ids_and_flagged_once(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    person = await _by_number(databases.app)
    other = await ready_person(databases.app, telegram_user_id=2, username="tamu")
    await connect_directly(databases.app, other, LID, phone="628990000099")
    with caplog.at_level("WARNING", logger="ava.whatsapp.number_rows"):
        _, first = await _startup_rekey(databases.app, {PHONE: LID})
        await _forget_asked(databases.app)
        _, second = await _startup_rekey(databases.app, {PHONE: LID})
    assert [(row.user_id, row.blocking_user_id) for row in first] == [(person, other)]
    assert second == []  # the admin is told once per row
    assert f"user_id={person} blocking_user_id={other}" in caplog.text
    assert PHONE not in caplog.text and LID not in caplog.text


async def test_rows_waha_answered_for_wait_a_day_and_failed_ones_do_not(
    databases: Databases,
) -> None:
    await _by_number(databases.app)
    failed = await ready_person(databases.app, telegram_user_id=3, username="baru")
    await connect_directly(databases.app, failed, "628990000097@c.us", phone="628990000097")
    async with databases.app.begin() as connection:
        await rekey_known_lids(connection, {PHONE: None}, ["628990000097"], datetime.now(UTC))
        due = await number_phones(connection, datetime.now(UTC))
        tomorrow = await number_phones(connection, datetime.now(UTC) + timedelta(days=1, hours=1))
    assert due == ["628990000097"]
    assert sorted(tomorrow) == sorted(["628990000097", PHONE])


async def test_a_number_the_service_did_not_mention_is_left_uncounted(
    databases: Databases,
) -> None:
    """Past the service's cap for one start: left for a later start, not counted failed."""
    person = await _by_number(databases.app)
    result, _ = await _startup_rekey(databases.app, {})
    assert result.outcomes == Counter()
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


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(500),
        httpx.Response(200, content=b"null"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"lid": 123}),
        httpx.Response(200, json={"lid": "garbage"}),
        httpx.Response(200, json={"lid": "1" * 51 + "@lid"}),
    ],
    ids=["500", "null", "list", "lid-not-text", "not-a-lid", "lid-ava-refuses"],
)
async def test_the_waha_lookup_refuses_any_answer_but_a_lid_or_none(
    answer: httpx.Response,
) -> None:
    async with _waha(answer, []) as client:
        with pytest.raises(UnreadableLookupError):
            await waha_lid_lookup(client, WAHA_URL, WAHA_KEY, "default")(PHONE)


async def test_the_command_never_keys_a_row_on_something_that_is_not_a_lid(
    databases: Databases,
) -> None:
    person = await _by_number(databases.app)
    async with _waha(httpx.Response(200, json={"lid": "garbage"}), []) as client:
        lookup = waha_lid_lookup(client, WAHA_URL, WAHA_KEY, "default")
        outcomes = await _rekey(databases.app, lookup, is_confirmed=True)
    assert outcomes == Counter({RekeyOutcome.LOOKUP_FAILED: 1})
    assert await whatsapp_id_of(databases.app, person) == NUMBER_ID


async def test_a_lookup_handing_back_anything_but_a_lid_fails(databases: Databases) -> None:
    person = await _by_number(databases.app)
    outcomes = await _rekey(databases.app, _waha_knows({PHONE: "garbage"}), is_confirmed=True)
    assert outcomes == Counter({RekeyOutcome.LOOKUP_FAILED: 1})
    assert await whatsapp_id_of(databases.app, person) == NUMBER_ID


def test_the_command_prints_counts_only_and_moves_nothing_without_yes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[bool] = []

    async def counted(
        _connection: AsyncConnection, _lookup: LidLookup, is_confirmed: bool
    ) -> RekeyResult:
        asked.append(is_confirmed)
        return RekeyResult(Counter({RekeyOutcome.REKEYED: 2, RekeyOutcome.NO_LID: 1}))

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
        "shared_lid: 0",
        "lookup_failed: 0",
    ]
    assert "dry run" in lines[-1]
    assert WAHA_KEY not in result.output and json.dumps(PHONE) not in result.output


async def test_two_numbers_waha_pairs_with_one_lid_both_stay_and_the_dry_run_says_so(
    databases: Databases,
) -> None:
    """One LID can't be two people's: neither row moves, in the dry run's count as in --yes."""
    first = await _by_number(databases.app)
    second = await ready_person(databases.app, telegram_user_id=2, username="tamu")
    await connect_directly(databases.app, second, "628990000098@c.us", phone="628990000098")
    lookup = _waha_knows({PHONE: LID, "628990000098": LID})
    dry = await _rekey(databases.app, lookup, is_confirmed=False)
    real = await _rekey(databases.app, lookup, is_confirmed=True)
    assert dry == real == Counter({RekeyOutcome.SHARED_LID: 2})
    assert await whatsapp_id_of(databases.app, first) == NUMBER_ID
    assert await whatsapp_id_of(databases.app, second) == "628990000098@c.us"


async def test_a_chat_connecting_mid_run_is_counted_taken_and_other_moves_are_kept(
    databases: Databases,
) -> None:
    """Another transaction connects the LID after the check: the move waits on the unique
    index, is refused once that commits, and only its own savepoint rolls back."""
    moved = await _by_number(databases.app)  # its number sorts first, so it moves first
    late = await ready_person(databases.app, telegram_user_id=2, username="tamu")
    await connect_directly(databases.app, late, "628990000099@c.us", phone="628990000099")
    newcomer = await ready_person(databases.app, telegram_user_id=3, username="baru")
    racing = await databases.app.connect()
    race = await racing.begin()

    async def lid_for(phone: str) -> str | None:
        if phone == PHONE:
            return LID
        await racing.execute(
            whatsapp_accounts.insert().values(
                user_id=newcomer, whatsapp_id="333000999@lid", connected_at=datetime.now(UTC)
            )
        )
        asyncio.get_running_loop().call_later(0.3, lambda: asyncio.ensure_future(race.commit()))
        return "333000999@lid"

    try:
        outcomes = await _rekey(databases.app, lid_for, is_confirmed=True)
    finally:
        await asyncio.sleep(0.4)
        await racing.close()
    assert outcomes == Counter({RekeyOutcome.REKEYED: 1, RekeyOutcome.TAKEN: 1})
    assert await whatsapp_id_of(databases.app, moved) == LID
    assert await whatsapp_id_of(databases.app, late) == "628990000099@c.us"  # left, flagged


def test_a_database_error_prints_no_lid_phone_or_error_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refused_text = f"duplicate key (whatsapp_id)=({LID}) phone {PHONE}"

    async def refused(
        _settings: AvaSettings, _work: Callable[[AsyncConnection], Awaitable[object]]
    ) -> object:
        raise IntegrityError(refused_text, None, Exception(refused_text))

    monkeypatch.setattr(cli, "_with_connection", refused)
    result = CliRunner().invoke(
        cli.app, ["whatsapp-rekey-numbers", "--yes"], env={"WAHA_API_KEY": WAHA_KEY}
    )
    assert result.exit_code == 1
    assert LID not in result.output and PHONE not in result.output
    assert "nothing moved" in result.output


async def test_a_database_error_in_the_rekey_route_answers_503_and_logs_its_type_only(
    databases: Databases, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The engine's error carries the statement's parameters, a number and a LID here: the
    route never lets them reach a log or the answer."""

    async def refused(*_args: object) -> tuple[RekeyResult, list[BlockedRow]]:
        raise OperationalError(
            "UPDATE whatsapp_accounts", {"lid": LID, "phone": PHONE}, Exception(PHONE)
        )

    monkeypatch.setattr(whatsapp_rekey, "rekey_known_lids", refused)
    async with talk(databases.app) as chat:
        with caplog.at_level("WARNING"):
            response = await chat.ava.post(
                "/v1/whatsapp/number-rows/rekeys", json={"lids": {PHONE: LID}}, headers=headers()
            )
    assert response.status_code == 503
    assert "whatsapp_rekey_database_error error_type=OperationalError" in caplog.text
    assert PHONE not in caplog.text + response.text and LID not in caplog.text + response.text
