"""One `ava-bot tell-terms` run at a time (D106, agreement/notice_runs.py): a second run is
refused, and a run that died is taken over once its lease runs out."""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import update

from ava.agreement.notice_runs import RUN_LEASE, start_run
from ava.content.notice_run_tables import terms_notice_runs

from ...conftest import Databases
from ...support.ava_client import ava_client, headers

RUNS = "/v1/terms-notice/runs"
DUE = "/v1/terms-notice/due"
IN_PROGRESS = 409


@pytest.fixture
async def client(databases: Databases) -> AsyncGenerator[httpx.AsyncClient]:
    async with ava_client(databases.app) as ava:
        yield ava


async def _start(client: httpx.AsyncClient) -> httpx.Response:
    return await client.post(RUNS, headers=headers())


async def test_a_second_run_is_refused_while_the_first_holds_the_lock(
    client: httpx.AsyncClient,
) -> None:
    assert (await _start(client)).status_code == 200
    second = await _start(client)
    assert second.status_code == IN_PROGRESS
    assert second.json()["detail"] == "another run is in progress"


async def test_a_run_that_ended_lets_the_next_one_start(client: httpx.AsyncClient) -> None:
    run_id = (await _start(client)).json()["run_id"]
    assert (await client.delete(f"{RUNS}/{run_id}", headers=headers())).status_code == 200
    assert (await _start(client)).status_code == 200


async def test_a_run_that_died_is_taken_over_once_its_lease_runs_out(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    old_run = (await _start(client)).json()["run_id"]
    long_ago = datetime.now(UTC) - RUN_LEASE - RUN_LEASE
    async with databases.app.begin() as connection:
        await connection.execute(update(terms_notice_runs).values(seen_at=long_ago))
    assert (await _start(client)).status_code == 200
    stale = await client.get(DUE, params={"run_id": old_run}, headers=headers())
    assert stale.status_code == IN_PROGRESS
    renewed = await client.put(f"{RUNS}/{old_run}", headers=headers())
    assert renewed.status_code == IN_PROGRESS


async def test_the_run_holding_the_lock_renews_it(client: httpx.AsyncClient) -> None:
    run_id = (await _start(client)).json()["run_id"]
    renewed = await client.put(f"{RUNS}/{run_id}", headers=headers())
    assert renewed.status_code == 200
    assert renewed.json() == {"status": "held"}


async def test_runs_starting_at_once_get_one_lock(databases: Databases) -> None:
    async def one_start() -> uuid.UUID | None:
        async with databases.app.begin() as connection:
            return await start_run(connection, datetime.now(UTC))

    started = await asyncio.gather(one_start(), one_start())
    assert sum(run_id is not None for run_id in started) == 1
