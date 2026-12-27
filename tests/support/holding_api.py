"""Helpers for the web's holding routes on Yosan's API (slice A3): a person with assets
switched on, a holding added the way the web's Add form adds one, and a kind of their own
(D61)."""

import uuid
from collections.abc import Mapping

import httpx

from ava.notices.assets import NOTICE_VERSION

from ..conftest import Databases
from .ava_client import add_person, headers

SWITCH_ON = {"is_on": True, "notice_version": NOTICE_VERSION, "channel": "web"}
GOLD = {"side": "owned", "kind": "gold", "name": "emas", "unit": "XAU", "amount_minor": 10_000}
LAND = {"side": "owned", "kind": "property", "name": "tanah", "unit": "IDR", "amount_minor": 300}


async def person_with_assets(
    databases: Databases, client: httpx.AsyncClient, is_on: bool = True
) -> uuid.UUID:
    user_id = await add_person(databases.app)
    if is_on:
        await client.post(f"/v1/people/{user_id}/assets", json=SWITCH_ON, headers=headers())
    return user_id


async def add_holding(
    client: httpx.AsyncClient,
    user_id: uuid.UUID,
    fields: Mapping[str, object] = GOLD,
    **changes: object,
) -> httpx.Response:
    return await client.post(
        f"/v1/people/{user_id}/holdings", json={**fields, **changes}, headers=headers()
    )


def holding_path(user_id: uuid.UUID, holding_id: str, rest: str = "") -> str:
    return f"/v1/people/{user_id}/holdings/{holding_id}{rest}"


SAHAM = {"name": "saham  INDONESIA", "side": "owned", "colour": "teal", "icon": "trending-up"}
STOCKS = {"side": "owned", "kind": "other", "name": "BBCA", "unit": "IDR", "amount_minor": 500}


def kinds_path(user_id: uuid.UUID, rest: str = "") -> str:
    return f"/v1/people/{user_id}/holdings/kinds{rest}"


async def add_kind(client: httpx.AsyncClient, user_id: uuid.UUID, **fields: str) -> httpx.Response:
    """One of the person's own asset kinds (D61), as Account's "+ Jenis baru" adds it."""
    return await client.post(kinds_path(user_id), json={**SAHAM, **fields}, headers=headers())
