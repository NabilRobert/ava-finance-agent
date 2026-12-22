"""The sheet's link and the A1 code (design, sections 1 and 4): only a Sheets link gives an id;
a code has no look-alikes, lasts 30 minutes, is one per person, and is kept only as a hash."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from ava.content.sheet_tables import sheet_link_codes
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.sheet.link import (
    CODE_ALPHABET,
    code_key,
    code_matches,
    hash_code,
    new_code,
    sheet_id_from,
    stored_code,
)

from ...conftest import Databases
from ...support.ava_client import add_person

SHEET_ID = "1AbCdEfGhIjKlMnOpQrStUvWxYz_0123456789-abc"
KEY = code_key(b"k" * 32)
NOW = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "link",
    [
        f"https://docs.google.com/spreadsheets/d/{SHEET_ID}",
        f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit#gid=0",
        f"  https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit?usp=sharing\n",
    ],
)
def test_a_sheets_link_gives_its_id(link: str) -> None:
    assert sheet_id_from(link) == SHEET_ID


@pytest.mark.parametrize(
    "link",
    [
        f"http://docs.google.com/spreadsheets/d/{SHEET_ID}/edit",
        f"https://docs.google.com.example.com/spreadsheets/d/{SHEET_ID}/edit",
        f"https://drive.google.com/file/d/{SHEET_ID}/view",
        f"https://example.com/?next=https://docs.google.com/spreadsheets/d/{SHEET_ID}",
        "https://docs.google.com/spreadsheets/d/short/edit",
        "https://docs.google.com/spreadsheets/d/../../etc/passwd0000000000000",
        f"https://docs.google.com/spreadsheets/d/{SHEET_ID}%2F..%2Fx/edit",
        "",
    ],
)
def test_anything_else_gives_no_id(link: str) -> None:
    assert sheet_id_from(link) is None


def test_the_code_alphabet_has_no_look_alikes() -> None:
    assert not set("0O1I") & set(CODE_ALPHABET)


def test_the_code_matches_ignoring_case_and_spaces() -> None:
    user_id = uuid.uuid4()
    assert code_matches(KEY, user_id, " 7kq 4mx ", hash_code(KEY, user_id, "7KQ4MX"))


def test_an_all_digit_code_read_back_as_a_number_matches() -> None:
    user_id = uuid.uuid4()
    assert code_matches(KEY, user_id, 234567, hash_code(KEY, user_id, "234567"))


def test_someone_elses_code_never_matches() -> None:
    theirs = hash_code(KEY, uuid.uuid4(), "7KQ4MX")
    assert not code_matches(KEY, uuid.uuid4(), "7KQ4MX", theirs)


async def _new_code(databases: Databases, user_id: uuid.UUID) -> str:
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        return (await new_code(connection, b"k" * 32, user_id, NOW)).code


async def test_a_code_has_six_characters_and_lasts_thirty_minutes(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    code = await _new_code(databases, user_id)
    async with databases.owner.connect() as connection:
        stored = await stored_code(connection, user_id)
    assert len(code) == 6 and set(code) <= set(CODE_ALPHABET)
    assert stored is not None and stored["expires_at"] == NOW + timedelta(minutes=30)


async def test_the_code_is_kept_only_as_a_keyed_hash(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    code = await _new_code(databases, user_id)
    async with databases.owner.connect() as connection:
        stored = await stored_code(connection, user_id)
    assert stored is not None
    assert code.encode() not in stored["code_hash"]
    assert stored["code_hash"] == hash_code(KEY, user_id, code)


async def test_a_new_code_replaces_the_live_one(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    first = await _new_code(databases, user_id)
    second = await _new_code(databases, user_id)
    async with databases.owner.connect() as connection:
        rows = (await connection.execute(select(sheet_link_codes.c.code_hash))).scalars().all()
    assert len(rows) == 1
    assert code_matches(KEY, user_id, second, rows[0])
    assert first == second or not code_matches(KEY, user_id, first, rows[0])
