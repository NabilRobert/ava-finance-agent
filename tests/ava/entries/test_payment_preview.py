"""What a loan would become, shown before a saved payment is changed or deleted (D162)."""

import uuid
from datetime import timedelta

import httpx
import pytest

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.holding_fixtures import NOW, switch_assets
from ...support.loan_drafts import (
    PAID_ON,
    change_saved,
    confirm,
    draft_from,
    owed,
    person_owing,
    saved_payment,
)

OWED = 15_000_000  # as person_owing types it
LEFT = OWED - 1_200_000  # once saved_payment is saved


async def _preview(
    client: httpx.AsyncClient, user_id: uuid.UUID, entry_id: str, **fields: object
) -> httpx.Response:
    body = {"user_id": str(user_id), **fields}
    path = f"/v1/entries/{entry_id}/loan-preview"
    return await client.post(path, json=body, headers=headers())


@pytest.mark.parametrize(
    ("fields", "after"),
    [
        ({"amount_minor": 1_500_000}, OWED - 1_500_000),
        ({"transaction_name": "bensin"}, OWED),
        ({"category": "Transport"}, LEFT),
        ({"deletes_entry": True}, OWED),
    ],
    ids=["new-amount", "no-longer-a-payment", "nothing-for-the-loan", "deleted"],
)
async def test_the_preview_says_what_the_loan_would_become_and_saves_nothing(
    databases: Databases, fields: dict[str, object], after: int
) -> None:
    me, loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        preview = (await _preview(client, me, entry_id, **fields)).json()
        unchanged = (await _preview(client, me, entry_id)).json()  # the entry is as it was
    assert preview["loan"] == {
        "holding_id": loan,
        "name": "motor",
        "currency": "IDR",
        "before_minor": LEFT,
        "after_minor": after,
        "is_closed": False,
    }
    assert unchanged["loan"]["after_minor"] == LEFT
    assert await owed(databases, me) == LEFT


async def test_saving_the_change_gives_what_the_preview_said(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        preview = (await _preview(client, me, entry_id, amount_minor=1_500_000)).json()
        await change_saved(client, me, entry_id, amount_minor=1_500_000)
    assert await owed(databases, me) == preview["loan"]["after_minor"]


async def test_an_entry_that_pays_no_loan_has_nothing_to_show(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "kopi 25rb")
        saved = await confirm(client, me, draft["draft_id"])
        preview = await _preview(client, me, saved["entry_id"], amount_minor=30_000)
    assert (preview.status_code, preview.json()["loan"]) == (200, None)


async def test_with_assets_off_the_loan_stays_hidden(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        async with databases.owner.begin() as connection:
            await switch_assets(connection, me, is_on=False, at=NOW + timedelta(days=1))
        preview = (await _preview(client, me, entry_id, deletes_entry=True)).json()
    assert preview["loan"] is None


async def test_a_closed_loan_says_it_is_closed(databases: Databases) -> None:
    me, loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        path = f"/v1/people/{me}/holdings/{loan}/close"
        closed = await client.post(path, json={"closed_on": PAID_ON.isoformat()}, headers=headers())
        assert closed.status_code == 200
        preview = (await _preview(client, me, entry_id, deletes_entry=True)).json()
    assert preview["loan"]["is_closed"] is True


async def test_someone_elses_entry_is_not_found(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    other = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        preview = await _preview(client, other, entry_id, deletes_entry=True)
    assert (preview.status_code, preview.json()["status"]) == (404, "entry_not_found")
