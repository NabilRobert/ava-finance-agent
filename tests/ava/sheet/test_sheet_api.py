"""The sheet's routes (A6a): its own opt-in after assets, a code, a check, the connection read
back for the person alone, switching off, and 503 without a Google key."""

import re

import pytest

from ava.content.asset_tables import feature_choices
from ava.content.sheet_tables import sheet_connections, sheet_link_codes, sheet_updates
from ava.notices.sheet import NOTICE_VERSION, notice_text

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.holding_api import SWITCH_ON
from ...support.sheet_api_client import (
    CALLER,
    SHEET_ID,
    SHEET_OFF,
    SHEET_ON,
    agreed_person,
    connect,
    count_rows,
    link_to,
    sheet_client,
    sheet_path,
)
from ...support.sheet_fakes import SERVICE_ACCOUNT, FakeSheets

NEW_SHEET_ID = "1ANewEmptySheet_abcdefghijklmnopqrstuvwxyz0"


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_the_notice_has_the_same_sections_in_each_language(language: str) -> None:
    text = notice_text(language)  # pyright: ignore[reportArgumentType]
    indonesian = notice_text("id")
    assert len(re.findall(r"^## ", text, re.M)) == len(re.findall(r"^## ", indonesian, re.M))


async def test_switching_the_sheet_on_with_assets_off_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with sheet_client(databases.app, FakeSheets()) as client:
        answer = await client.post(sheet_path(user_id, "/choice"), json=SHEET_ON, headers=CALLER)
    assert (answer.status_code, answer.json()["reason"]) == (403, "assets_off")
    assert await count_rows(databases, feature_choices) == 0


async def test_switching_on_under_an_older_notice_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    stale = {**SHEET_ON, "notice_version": NOTICE_VERSION + 1}
    async with sheet_client(databases.app, FakeSheets()) as client:
        await client.post(f"/v1/people/{user_id}/assets", json=SWITCH_ON, headers=CALLER)
        answer = await client.post(sheet_path(user_id, "/choice"), json=stale, headers=CALLER)
    assert (answer.status_code, await count_rows(databases, feature_choices)) == (409, 1)


async def test_a_notice_version_past_postgres_integer_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    too_big = {**SHEET_OFF, "notice_version": 2**31}
    async with sheet_client(databases.app, FakeSheets()) as client:
        await client.post(f"/v1/people/{user_id}/assets", json=SWITCH_ON, headers=CALLER)
        answer = await client.post(sheet_path(user_id, "/choice"), json=too_big, headers=CALLER)
    assert answer.status_code == 422


async def test_a_code_is_refused_until_the_sheet_is_switched_on(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with sheet_client(databases.app, FakeSheets()) as client:
        await client.post(f"/v1/people/{user_id}/assets", json=SWITCH_ON, headers=CALLER)
        answer = await client.post(sheet_path(user_id, "/code"), headers=CALLER)
    assert (answer.status_code, await count_rows(databases, sheet_link_codes)) == (403, 0)


async def test_a_connected_sheet_reads_back_with_its_link(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        status = await connect(client, sheets, user_id)
        read = (await client.get(sheet_path(user_id), headers=CALLER)).json()
    assert (status, read["assets_on"], read["is_on"]) == ("connected", True, True)
    assert read["address"] == SERVICE_ACCOUNT
    assert read["connection"]["status"] == "connected"
    assert read["connection"]["link"] == f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit"


async def test_a_check_before_any_code_answers_with_a_new_code(databases: Databases) -> None:
    link = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit"
    async with sheet_client(databases.app, FakeSheets()) as client:
        user_id = await agreed_person(databases, client)
        answer = await client.post(
            sheet_path(user_id, "/check"), json={"link": link}, headers=CALLER
        )
    body = answer.json()
    assert (body["status"], body["problem"], len(body["code"])) == ("problem", "code_expired", 6)


async def test_someone_else_reads_none_of_my_sheet(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        me = await agreed_person(databases, client)
        await connect(client, sheets, me)
        someone_else = await agreed_person(databases, client)
        theirs = (await client.get(sheet_path(someone_else), headers=CALLER)).json()
    assert theirs["connection"] is None


async def test_someone_else_cant_connect_my_sheet(databases: Databases) -> None:
    sheets = FakeSheets()
    link = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit"
    async with sheet_client(databases.app, sheets) as client:
        me = await agreed_person(databases, client)
        my_code = (await client.post(sheet_path(me, "/code"), headers=CALLER)).json()["code"]
        sheets.add_sheet(SHEET_ID, a1=my_code)
        someone_else = await agreed_person(databases, client)
        await client.post(sheet_path(someone_else, "/code"), headers=CALLER)
        answer = await client.post(
            sheet_path(someone_else, "/check"), json={"link": link}, headers=CALLER
        )
    assert answer.json()["problem"] == "wrong_code"
    assert await count_rows(databases, sheet_connections) == 0


async def test_switching_off_deletes_the_connection_its_queue_row_and_code(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        await connect(client, sheets, user_id)
        await client.post(sheet_path(user_id, "/code"), headers=CALLER)
        answer = await client.post(sheet_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
        read = (await client.get(sheet_path(user_id), headers=CALLER)).json()
    left = [
        await count_rows(databases, table)
        for table in (sheet_connections, sheet_updates, sheet_link_codes)
    ]
    assert (answer.status_code, left, read["is_on"]) == (200, [0, 0, 0], False)


async def test_without_a_google_key_the_sheet_routes_answer_503(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with sheet_client(databases.app, None) as client:
        read = await client.get(sheet_path(user_id), headers=CALLER)
        code = await client.post(sheet_path(user_id, "/code"), headers=CALLER)
    assert (read.status_code, code.status_code) == (503, 503)
    assert "GOOGLE_SHEETS_KEY_FILE is not set" in read.json()["detail"]


async def test_switching_off_works_without_a_google_key(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with sheet_client(databases.app, None) as client:
        answer = await client.post(sheet_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
    assert answer.json()["is_on"] is False


@pytest.mark.usefixtures("japanese_on")
async def test_ganti_sheet_on_telegram_keeps_the_theme_and_language_picked_before(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        code = (await client.post(sheet_path(user_id, "/code"), headers=CALLER)).json()["code"]
        sheets.add_sheet(SHEET_ID, a1=code)
        on_the_web = {"link": link_to(SHEET_ID), "theme": "dun"}
        await client.post(sheet_path(user_id, "/check"), json=on_the_web, headers=CALLER)
        await client.patch(sheet_path(user_id), json={"language": "ja"}, headers=CALLER)
        replaced = await connect(client, sheets, user_id, NEW_SHEET_ID)  # no theme, as the bot
        found = (await client.get(sheet_path(user_id), headers=CALLER)).json()["connection"]
    assert replaced == "connected"
    assert (found["theme"], found["language"]) == ("dun", "ja")
