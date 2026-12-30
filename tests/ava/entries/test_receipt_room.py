"""Room for receipts (D68): the PDF size limit, the daily quota per owner and the disk floor."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select, update

from ava.content.tables import attachments
from ava.entries import receipt_room
from ava.entries.file_store import FileStore
from ava.entries.files import MAX_PDF_BYTES, PDF, FileRefusedError, check_file
from ava.metadata.tables import requests
from ava.metadata.vocabulary import RefusalReason
from bot.lines_en import EN
from bot.lines_id import ID
from bot.lines_ja import JA

from ...conftest import Databases
from ...support.ava_client import add_person, attach_form, ava_client, headers, jpeg
from ...support.bot_conversation import is_saved_card, talk_to_bot
from ...support.fake_telegram import last_buttons

PDF_START = b"%PDF-1.7\n"


async def _attach(client: httpx.AsyncClient, user_id: uuid.UUID) -> httpx.Response:
    files = {"file": ("r.jpg", jpeg(64, 64), "image/jpeg")}
    return await client.post(
        "/v1/attachments", data=attach_form(user_id), files=files, headers=headers()
    )


def _refusal(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["reason"]


def test_a_pdf_of_2_mb_is_kept_as_sent() -> None:
    raw = PDF_START + b"0" * (MAX_PDF_BYTES - len(PDF_START))
    assert check_file(raw).media_type == PDF


def test_a_pdf_over_2_mb_is_refused_as_too_large() -> None:
    raw = PDF_START + b"0" * MAX_PDF_BYTES
    with pytest.raises(FileRefusedError) as refusal:
        check_file(raw)
    assert refusal.value.reason == RefusalReason.FILE_TOO_LARGE


async def test_a_receipt_past_the_daily_quota_is_refused_as_rate_limited(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        first = await _attach(client, me)
        async with databases.owner.connect() as connection:
            one_receipt = await connection.scalar(select(attachments.c.size_bytes))
        assert first.status_code == 200 and one_receipt is not None
        monkeypatch.setattr(receipt_room, "RECEIPT_BYTES_PER_DAY", one_receipt + 1)
        second = await _attach(client, me)
    assert _refusal(second) == (429, "rate_limited")


async def test_the_quota_counts_only_the_last_24_hours(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _attach(client, me)
        async with databases.owner.begin() as connection:
            one_receipt = await connection.scalar(select(attachments.c.size_bytes))
            yesterday = datetime.now(UTC) - receipt_room.QUOTA_WINDOW - timedelta(minutes=1)
            await connection.execute(update(attachments).values(created_at=yesterday))
        assert one_receipt is not None
        monkeypatch.setattr(receipt_room, "RECEIPT_BYTES_PER_DAY", one_receipt + 1)
        again = await _attach(client, me)
    assert again.status_code == 200


async def test_one_owners_receipts_do_not_count_against_another(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    me, someone_else = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _attach(client, me)
        async with databases.owner.connect() as connection:
            one_receipt = await connection.scalar(select(attachments.c.size_bytes))
        assert one_receipt is not None
        monkeypatch.setattr(receipt_room, "RECEIPT_BYTES_PER_DAY", one_receipt + 1)
        theirs = await _attach(client, someone_else)
    assert theirs.status_code == 200


async def test_receipts_are_refused_while_the_disk_is_short_of_space(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    me = await add_person(databases.app)
    more_than_any_disk = 1 << 62
    monkeypatch.setattr(receipt_room, "MIN_FREE_DISK_BYTES", more_than_any_disk)
    async with ava_client(databases.app, files_dir=tmp_path) as client:
        response = await _attach(client, me)
    assert _refusal(response) == (503, "overloaded")
    assert not list(tmp_path.rglob("*.sealed"))  # nothing written
    async with databases.owner.connect() as connection:
        reason = await connection.scalar(select(requests.c.refusal_reason))
    assert reason == "overloaded"


@pytest.mark.real_disk
def test_free_space_is_measured_without_making_the_folder(tmp_path: Path) -> None:
    root = tmp_path / "not" / "made" / "yet"
    assert FileStore(root).free_bytes() > 0
    assert not (tmp_path / "not").exists()


async def test_the_bot_says_when_a_photo_was_not_kept_but_the_entry_was(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(receipt_room, "MIN_FREE_DISK_BYTES", 1 << 62)
    async with talk_to_bot(databases, tmp_path) as talk:
        await talk.agree_and_set_up()
        await talk.person.send_photo(caption="struk indomaret 85rb")
        await talk.person.tap(last_buttons(talk.session)[0])
        card = talk.seen()[-1]
        assert is_saved_card(card, "Saved", "struk indomaret", "Rp85.000")
        assert card.endswith(EN.photo_not_kept)
        assert await talk.count(attachments) == 0


@pytest.mark.parametrize(
    "photo_not_kept", [EN.photo_not_kept, ID.photo_not_kept, JA.photo_not_kept]
)
def test_a_photo_not_kept_points_to_the_web_never_to_sending_it_again(photo_not_kept: str) -> None:
    """A bot photo always starts a new draft, so "send it again" would record the spending
    twice (bug 55); the web adds a photo to the saved entry."""
    assert "/web" in photo_not_kept
    assert "again" not in photo_not_kept and "lagi" not in photo_not_kept
