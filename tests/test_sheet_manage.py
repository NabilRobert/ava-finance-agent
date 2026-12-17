"""Keeping a connected sheet up (src/ava/api_sheet_manage.py): Perbarui sekarang, Bahasa sheet,
🔁 Coba lagi on a lost sheet, the bot's one message per loss, and the "stopped" line written
on Putuskan and Ganti sheet (src/ava/sheet/stopped.py)."""

import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import select, update

from ava.agreement import CURRENT_VERSION
from ava.agreement.acceptance import record_acceptance
from ava.api_sheet_manage import PAUSED
from ava.content.sheet_tables import SheetLanguage, sheet_connections, sheet_updates
from ava.content.tables import users
from ava.metadata.vocabulary import AgreementChannel
from ava.sheet.render import render_update
from ava.sheet.stopped import StoppedSheet, stopped_requests
from ava.sheet.update import Outcome, update_sheet
from tests.conftest import Databases
from tests.sheet_api_client import (
    CALLER,
    SHEET_ID,
    SHEET_OFF,
    agreed_person,
    connect,
    services_like,
    sheet_client,
    sheet_path,
)
from tests.sheet_fakes import EDITOR, VIEWER, FakeSheets

NEW_SHEET_ID = "1ANewEmptySheet_abcdefghijklmnopqrstuvwxyz0"
TELEGRAM_ID = 424242


async def _connected(
    databases: Databases, client: httpx.AsyncClient, sheets: FakeSheets
) -> uuid.UUID:
    user_id = await agreed_person(databases, client)
    assert await connect(client, sheets, user_id) == "connected"
    async with databases.app.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(telegram_user_id=TELEGRAM_ID)
        )
    async with databases.owner.begin() as connection:  # D35: on Telegram, after accepting
        await record_acceptance(
            connection, user_id, CURRENT_VERSION, AgreementChannel.BOT, datetime.now(UTC)
        )
    return user_id


async def _write_once(databases: Databases, sheets: FakeSheets, user_id: uuid.UUID) -> None:
    """The queue's first write, so the sheet has a last write on record."""
    services = services_like(sheets)
    outcome = await update_sheet(databases.app, services, user_id, datetime.now(UTC), render_update)
    assert outcome == Outcome.WRITTEN


async def _lose(
    databases: Databases, sheets: FakeSheets, user_id: uuid.UUID, shared_as: str | None
) -> None:
    """The person changes the sharing in Google, then the queue's next update finds it."""
    sheets.sheets[SHEET_ID].shared_as = shared_as
    services = services_like(sheets)
    outcome = await update_sheet(databases.app, services, user_id, datetime.now(UTC), render_update)
    assert outcome == Outcome.LOST


async def _lost_for(client: httpx.AsyncClient, user_id: uuid.UUID) -> list[dict[str, object]]:
    listed = (await client.get("/v1/sheet/lost", headers=CALLER)).json()["sheets"]
    return [loss for loss in listed if loss["user_id"] == str(user_id)]


async def _queued(databases: Databases, user_id: uuid.UUID) -> bool:
    async with databases.owner.connect() as connection:
        found = await connection.scalar(
            select(sheet_updates.c.user_id).where(sheet_updates.c.user_id == user_id)
        )
    return found is not None


async def _drop_queue_row(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(sheet_updates.delete().where(sheet_updates.c.user_id == user_id))


async def test_perbarui_sekarang_makes_the_sheet_due(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        await _drop_queue_row(databases, user_id)
        answer = await client.post(sheet_path(user_id, "/refresh"), headers=CALLER)
    assert (answer.json(), await _queued(databases, user_id)) == ({"status": "due"}, True)


async def test_a_second_refresh_within_a_minute_is_refused(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        await client.post(sheet_path(user_id, "/refresh"), headers=CALLER)
        again = await client.post(sheet_path(user_id, "/refresh"), headers=CALLER)
    assert again.status_code == 429


async def test_refresh_with_no_sheet_connected_is_404(databases: Databases) -> None:
    async with sheet_client(databases.app, FakeSheets()) as client:
        user_id = await agreed_person(databases, client)
        answer = await client.post(sheet_path(user_id, "/refresh"), headers=CALLER)
    assert answer.status_code == 404


async def test_refresh_on_a_paused_sheet_says_its_paused(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        await connect(client, sheets, user_id)
        async with databases.owner.begin() as connection:
            await connection.execute(sheet_connections.update().values(status="paused"))
        answer = await client.post(sheet_path(user_id, "/refresh"), headers=CALLER)
    assert (answer.status_code, answer.json()["detail"]) == (409, PAUSED)


async def test_bahasa_sheet_changes_the_language_and_makes_the_sheet_due(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        await _drop_queue_row(databases, user_id)
        answer = await client.patch(sheet_path(user_id), json={"language": "ja"}, headers=CALLER)
        read = (await client.get(sheet_path(user_id), headers=CALLER)).json()
    assert answer.json()["language"] == "ja"
    assert read["connection"]["language"] == "ja"
    assert await _queued(databases, user_id)


async def test_an_unknown_sheet_language_is_refused(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        answer = await client.patch(sheet_path(user_id), json={"language": "fr"}, headers=CALLER)
    assert answer.status_code == 422


async def test_unsharing_lists_the_loss_once_for_the_bot(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        await _lose(databases, sheets, user_id, None)
        first = await _lost_for(client, user_id)
        told = await client.post(
            sheet_path(user_id, "/lost-told"), json={"lost_at": first[0]["lost_at"]}, headers=CALLER
        )
        second = await _lost_for(client, user_id)
    assert [(loss["telegram_user_id"], loss["lost_reason"]) for loss in first] == [
        (TELEGRAM_ID, "not_found")
    ]
    assert (told.json(), second) == ({"status": "told"}, [])


async def test_a_person_not_on_telegram_isnt_listed(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await agreed_person(databases, client)
        await connect(client, sheets, user_id)
        await _lose(databases, sheets, user_id, None)
        assert await _lost_for(client, user_id) == []


async def test_coba_lagi_after_sharing_again_brings_the_sheet_back(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        await _write_once(databases, sheets, user_id)
        await _lose(databases, sheets, user_id, None)
        sheets.sheets[SHEET_ID].shared_as = EDITOR
        writes_before = len(sheets.writes())
        answer = await client.post(sheet_path(user_id, "/retry"), headers=CALLER)
        read = (await client.get(sheet_path(user_id), headers=CALLER)).json()
        listed = await _lost_for(client, user_id)
    assert answer.json() == {"status": "connected"}
    assert (read["connection"]["status"], listed) == ("connected", [])
    assert len(sheets.writes()) == writes_before + 1  # written at once, not skipped as the same


async def test_coba_lagi_on_a_sheet_still_unshared_says_so_and_sends_no_message(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        await _lose(databases, sheets, user_id, None)
        loss = (await _lost_for(client, user_id))[0]
        await client.post(
            sheet_path(user_id, "/lost-told"), json={"lost_at": loss["lost_at"]}, headers=CALLER
        )
        answer = await client.post(sheet_path(user_id, "/retry"), headers=CALLER)
        listed = await _lost_for(client, user_id)
    assert answer.json() == {"status": "problem", "problem": "cant_open"}
    assert listed == []


async def test_coba_lagi_on_a_viewer_share_asks_for_editor(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        await _lose(databases, sheets, user_id, None)
        sheets.sheets[SHEET_ID].shared_as = VIEWER
        answer = await client.post(sheet_path(user_id, "/retry"), headers=CALLER)
    assert answer.json() == {"status": "problem", "problem": "viewer_only"}


async def test_coba_lagi_on_a_sheet_that_isnt_lost_is_refused(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        answer = await client.post(sheet_path(user_id, "/retry"), headers=CALLER)
    assert answer.status_code == 409


async def test_a_new_loss_after_sharing_again_is_told_again(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        await _lose(databases, sheets, user_id, None)
        first = (await _lost_for(client, user_id))[0]
        await client.post(
            sheet_path(user_id, "/lost-told"), json={"lost_at": first["lost_at"]}, headers=CALLER
        )
        sheets.sheets[SHEET_ID].shared_as = EDITOR
        await client.post(sheet_path(user_id, "/retry"), headers=CALLER)
        await _lose(databases, sheets, user_id, None)
        again = await _lost_for(client, user_id)
    assert len(again) == 1
    assert str(again[0]["lost_at"]) > str(first["lost_at"])


async def test_putuskan_writes_the_stopped_line_on_the_sheet(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        before = len(sheets.sheets[SHEET_ID].batches)
        await client.post(sheet_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
    last = sheets.sheets[SHEET_ID].batches[-1]
    assert len(sheets.sheets[SHEET_ID].batches) == before + 1
    assert "berhenti memperbarui" in str(last)


async def test_putuskan_on_a_lost_sheet_still_disconnects(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        await _lose(databases, sheets, user_id, None)
        answer = await client.post(sheet_path(user_id, "/choice"), json=SHEET_OFF, headers=CALLER)
        read = (await client.get(sheet_path(user_id), headers=CALLER)).json()
    assert (answer.status_code, read["connection"]) == (200, None)


async def test_ganti_sheet_writes_the_stopped_line_on_the_old_sheet_only(
    databases: Databases,
) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        assert await connect(client, sheets, user_id, NEW_SHEET_ID) == "connected"
        read = (await client.get(sheet_path(user_id), headers=CALLER)).json()
    assert "berhenti memperbarui" in str(sheets.sheets[SHEET_ID].batches[-1])
    assert "berhenti memperbarui" not in str(sheets.sheets[NEW_SHEET_ID].batches)
    assert NEW_SHEET_ID in read["connection"]["link"]


def test_the_stopped_line_follows_the_sheets_language_and_time_zone() -> None:
    sheet = StoppedSheet(SHEET_ID, (1, 2), SheetLanguage.JA, "Asia/Tokyo")
    late_evening_in_jakarta = datetime(2026, 12, 14, 16, 30, tzinfo=UTC)  # 15 Dec in Tokyo
    requests = stopped_requests(sheet, late_evening_in_jakarta)
    assert [request["updateCells"]["start"]["sheetId"] for request in requests] == [1, 2]
    assert "2026年12月15日" in str(requests[0])


async def test_google_failing_shows_since_when_on_the_read(databases: Databases) -> None:
    sheets = FakeSheets()
    failing_since = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)
    async with sheet_client(databases.app, sheets) as client:
        user_id = await _connected(databases, client, sheets)
        async with databases.owner.begin() as connection:
            await connection.execute(
                update(sheet_updates)
                .where(sheet_updates.c.user_id == user_id)
                .values(failing_since=failing_since, tries=30)
            )
        read = (await client.get(sheet_path(user_id), headers=CALLER)).json()
    assert read["connection"]["failing_since"] == failing_since.isoformat()


async def test_someone_else_cant_refresh_or_retry_my_sheet(databases: Databases) -> None:
    sheets = FakeSheets()
    async with sheet_client(databases.app, sheets) as client:
        me = await _connected(databases, client, sheets)
        await _lose(databases, sheets, me, None)
        someone_else = await agreed_person(databases, client)
        retry = await client.post(sheet_path(someone_else, "/retry"), headers=CALLER)
    async with databases.owner.connect() as connection:
        status = await connection.scalar(
            select(sheet_connections.c.status).where(sheet_connections.c.user_id == me)
        )
    assert (retry.status_code, status) == (409, "lost")
