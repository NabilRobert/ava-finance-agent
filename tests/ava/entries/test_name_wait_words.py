"""Which words after a bare amount name it (D112). Questions, reports, acknowledgements and
WhatsApp's typed words, sent from any channel, are answered as themselves and the amount
keeps waiting. A plain name still names it, and a repeat of the bare amount replays what
became of it."""

import uuid

import httpx
import pytest
from sqlalchemy import func, select

from ava.content.tables import entry_drafts
from ava.entries.draft_changes import AWAITING_NAME

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.category_client import FakeCategoriser, services_for
from ...support.entry_json import EntryDraftJson

QUESTIONS_AND_CHAT = (
    "saldo", "cek saldo", "sisa uang", "laporan", "pengeluaranku", "ringkasan",
    "brp pengeluaran bulan ini", "gimana keuanganku", "kenapa boros", "siap", "mantap", "wkwk",
    "ok sip",
)  # fmt: skip
QUESTIONS_BACK = ("apa?", "berapa?", "maksudnya?")
# WhatsApp reads these before Ava; typed on Telegram or the web, they reach the wait.
TYPED_WORDS = (
    "ya", "iya", "simpan", "ubah", "ganti", "topik baru", "nanti", "lapor", "web", "setuju",
    "urungkan",
)  # fmt: skip
NAMES = ("kopi", "gaji", "bensin", "コーヒー", "es teh", "pulsa", "makan siang")
WHATSAPP_FORMATTED = ("```25rb```", "_25rb_", "~25rb~", "*25rb*")


async def _draft(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str, key: str | None = None
) -> EntryDraftJson:
    """`key`: the idempotency key, to send a repeat; None: a new one each time."""
    body = {"user_id": str(user_id), "text": text}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers(key))).json()


async def _waits(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        waiting = entry_drafts.c.transaction_name == AWAITING_NAME
        count = select(func.count()).select_from(entry_drafts).where(waiting)
        return await connection.scalar(count) or 0


@pytest.mark.parametrize("message", (*QUESTIONS_AND_CHAT, *QUESTIONS_BACK, *TYPED_WORDS))
async def test_a_question_chat_or_typed_word_is_not_the_name_and_pays_no_model(
    databases: Databases, message: str
) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser()
    async with ava_client(databases.app, services_for(model)) as client:
        await _draft(client, user_id, "25rb")
        answer = await _draft(client, user_id, message)
    assert answer["status"] == "not_an_entry"  # the front end answers it as itself
    assert model.asked == []


@pytest.mark.parametrize("message", (*QUESTIONS_AND_CHAT, *QUESTIONS_BACK, *TYPED_WORDS))
async def test_the_amount_still_waits_after_a_question_chat_or_typed_word(
    databases: Databases, message: str
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        await _draft(client, user_id, message)
    assert await _waits(databases) == 1


@pytest.mark.parametrize("name", NAMES)
async def test_a_plain_name_still_names_the_amount(databases: Databases, name: str) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        named = await _draft(client, user_id, name)
    assert (named["status"], named["transaction_name"]) == ("draft", name)


@pytest.mark.parametrize("typed", WHATSAPP_FORMATTED)
async def test_a_bare_amount_in_whatsapp_formatting_waits_for_its_name(
    databases: Databases, typed: str
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        asked = await _draft(client, user_id, typed)
    assert asked["status"] == "needs_name"


async def test_a_repeat_of_the_bare_amount_after_its_name_shows_the_named_draft(
    databases: Databases,
) -> None:
    """A client retrying "25rb" after a restart must not be asked for a name again."""
    user_id, key = await add_person(databases.app), str(uuid.uuid4())
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb", key)
        await _draft(client, user_id, "kopi")
        repeat = await _draft(client, user_id, "25rb", key)
    assert (repeat["status"], repeat["transaction_name"]) == ("draft", "kopi")


async def test_a_repeat_of_the_bare_amount_after_a_cancel_says_cancelled(
    databases: Databases,
) -> None:
    user_id, key = await add_person(databases.app), str(uuid.uuid4())
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb", key)
        await _draft(client, user_id, "batal")
        repeat = await _draft(client, user_id, "25rb", key)
    assert repeat["status"] == "name_cancelled"


async def test_a_repeat_of_the_bare_amount_while_it_waits_still_asks(
    databases: Databases,
) -> None:
    user_id, key = await add_person(databases.app), str(uuid.uuid4())
    async with ava_client(databases.app) as client:
        asked = await _draft(client, user_id, "25rb", key)
        repeat = await _draft(client, user_id, "25rb", key)
    assert repeat == asked
