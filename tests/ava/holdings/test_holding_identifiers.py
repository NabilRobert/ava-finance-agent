"""No plate or certificate numbers are kept with a holding (AS3): a vehicle's plate, or a
land, house or vehicle certificate's number (SHM, SHGB, BPKB, "sertifikat"), is refused in
a holding's name, description and drafted message, as a card number is. Everyday words
about a holding, with years, sizes and amounts, are kept."""

import uuid

import httpx
import pytest

from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.holding_api import LAND, add_holding, holding_path, person_with_assets

IDENTIFIERS = (
    "Avanza B 1234 XYZ",
    "motor D 4567 AB",
    "SHM no. 1234",
    "sertifikat 3201234567",
    "BPKB M-01234567",
    "SHGB nomor 00456",
)
EVERYDAY = (
    "rumah di Bandung, dibeli dengan KPR",
    "tanah 300 m2 di Bogor, beli 2021",
    "Avanza 2019 putih",
    "emas antam 10 gram",
    "rumah tipe 36",
)


async def _added(client: httpx.AsyncClient, user_id: uuid.UUID, **fields: str) -> httpx.Response:
    return await add_holding(client, user_id, LAND, **fields)


@pytest.mark.parametrize("identifier", IDENTIFIERS)
async def test_a_name_with_a_plate_or_certificate_number_is_refused(
    databases: Databases, identifier: str
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        refused = await _added(client, user_id, name=identifier)
    assert (refused.status_code, refused.json().get("detail")) == (422, "sensitive_number")


@pytest.mark.parametrize("identifier", IDENTIFIERS)
async def test_a_description_with_a_plate_or_certificate_number_is_refused_in_the_drawer(
    databases: Databases, identifier: str
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id = (await _added(client, user_id)).json()["holding_id"]
        path = holding_path(user_id, holding_id)
        refused = await client.patch(path, json={"description": identifier}, headers=headers())
    assert (refused.status_code, refused.json().get("detail")) == (422, "sensitive_number")


async def test_a_drafted_message_with_a_plate_is_never_kept(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        body = {"user_id": str(user_id), "text": "aset mobil B 1234 XYZ 150jt"}
        drafted = await client.post("/v1/holdings/drafts", json=body, headers=headers())
    assert drafted.json()["status"] == "sensitive_number"


@pytest.mark.parametrize("everyday", EVERYDAY)
async def test_everyday_words_about_a_holding_are_kept(databases: Databases, everyday: str) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        added = await _added(client, user_id, name="tanah", description=everyday)
    assert added.status_code == 201
