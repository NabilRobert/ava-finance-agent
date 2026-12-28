"""The code that switches a paid plan on, and the button that needs none (D134)."""

import asyncio

import httpx
import pytest
from sqlalchemy import func, select

from ava.content.plan_tables import paid_periods
from ava.payments.activation import CODE_TRIES_PER_HOUR

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.payments import (
    Payer,
    add_payer,
    decide,
    paying_ava,
    post_sign_up,
    send_code,
    send_proof,
)


async def _approved_code(client: httpx.AsyncClient, payer: Payer) -> str:
    request_id = (await post_sign_up(client, payer)).json()["request_id"]
    await send_proof(client, payer)
    return (await decide(client, request_id, "approve")).json()["request"]["code"]


def _other_than(code: str) -> str:
    return "10001" if code != "10001" else "10002"


@pytest.mark.parametrize("is_button", [True, False])
async def test_the_code_or_the_button_switches_the_plan_on(
    databases: Databases, is_button: bool
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        code = await _approved_code(client, payer)
        done = (await send_code(client, payer, None if is_button else code)).json()
        mine = (await client.get(payer.path, headers=headers())).json()["request"]
    assert done["status"] == "active"
    assert (mine["state"], mine["active_until"]) == ("active", done["active_until"])
    assert mine["code"] is None  # used: nothing left to copy


async def test_a_used_code_says_the_plan_is_already_on(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        code = await _approved_code(client, payer)
        first = (await send_code(client, payer, code)).json()
        again = (await send_code(client, payer, code)).json()
        button = (await send_code(client, payer, None)).json()
    assert again == button == {"status": "already_active", "active_until": first["active_until"]}


async def test_a_code_sent_twice_at_once_opens_one_period(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        code = await _approved_code(client, payer)
        both = await asyncio.gather(*(send_code(client, payer, code) for _ in range(2)))
    assert sorted(each.json()["status"] for each in both) == ["active", "already_active"]
    async with databases.owner.connect() as connection:
        periods = await connection.scalar(select(func.count()).select_from(paid_periods))
    assert periods == 1


async def test_a_wrong_code_leaves_the_right_one_working(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        code = await _approved_code(client, payer)
        wrong = (await send_code(client, payer, _other_than(code))).json()
        right = (await send_code(client, payer, code)).json()
    assert wrong == {"status": "wrong_code", "active_until": None}
    assert right["status"] == "active"


async def test_someone_elses_code_works_for_nobody_else_and_tells_nothing(
    databases: Databases,
) -> None:
    owner, stranger, waiting = [await add_payer(databases) for _ in range(3)]
    async with paying_ava(databases) as client:
        code = await _approved_code(client, owner)
        await _approved_code(client, waiting)
        from_stranger = (await send_code(client, stranger, code)).json()
        from_waiting = (await send_code(client, waiting, code)).json()
        from_owner = (await send_code(client, owner, code)).json()
        once_used = (await send_code(client, stranger, code)).json()
    # The same words as for a code nobody has.
    assert from_stranger == once_used == {"status": "no_code", "active_until": None}
    assert from_waiting == {"status": "wrong_code", "active_until": None}
    assert from_owner["status"] == "active"


async def test_the_button_does_nothing_before_approval(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await post_sign_up(client, payer)
        await send_proof(client, payer)
        response = await send_code(client, payer, None)
    assert response.json() == {"status": "no_code", "active_until": None}


async def test_guessing_codes_is_stopped_but_the_button_still_works(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        code = await _approved_code(client, payer)
        for _ in range(CODE_TRIES_PER_HOUR):
            assert (await send_code(client, payer, _other_than(code))).status_code == 200
        stopped = await send_code(client, payer, code)
        button = await send_code(client, payer, None)
    assert (stopped.status_code, stopped.json()["reason"]) == (429, "rate_limited")
    assert button.json()["status"] == "active"
