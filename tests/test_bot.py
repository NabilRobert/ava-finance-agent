"""The Telegram bot, end to end: a fake Telegram on one side, Ava on a test database on the other.

Slice 4's check: start → waiting → approved → draft → ✅ → ask → answer →
photo → deletion, with Arthur told about newcomers and nobody else.
"""

import re
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from aiogram import Bot
from aiogram.methods import SendMessage, SetMyCommands
from aiogram.types import LinkPreviewOptions
from sqlalchemy import func, select

from ava.agreement import CURRENT_VERSION
from ava.api import create_app
from ava.approvals import decide, decide_business
from ava.businesses import create_business, create_invite
from ava.content.chat_tables import chat_messages
from ava.content.tables import attachments, ledger_entries, users
from ava.settings import AvaSettings
from ava_client import AvaClient
from bot import replies
from bot.app import build_dispatcher, publish_commands
from bot.lines_en import EN
from bot.people import BotContext
from bot.settings import BotSettings
from tests.ava_client import CALLER_KEY, MASTER_KEY, OPERATOR_CONTACT, OPERATOR_NAME, add_person
from tests.conftest import Databases
from tests.fake_telegram import FAKE_TOKEN, FakeSession, Person, last_buttons, texts_to
from tests.scripted_model import scripted_model, services_with

ADMIN_ID = 9000
PERSON_ID = 4242


def _answer_from_entries(results: list[Any]) -> str:
    entries = [entry for result in results for entry in result.content["entries"]]
    cited = " ".join(f"[entry:{entry['entry_id']}]" for entry in entries)
    return f"You have {len(entries)} entries. {cited}"


def is_saved_card(text: str, heading: str, *entry: str) -> bool:
    """A saved card: "✅ <heading> · HH:MM" (the time Yosan saved it), then the entry's
    pieces in order in the box, whatever stands between them (the day, the padding)."""
    heading_line, _, box = text.partition("\n")
    if re.fullmatch(rf"✅ {re.escape(heading)} · \d\d:\d\d", heading_line) is None:
        return False
    return has_in_order(box, *entry)


def has_in_order(text: str, *pieces: str) -> bool:
    return re.search(".*".join(map(re.escape, pieces)), text, re.DOTALL) is not None


@dataclass
class Conversation:
    person: Person
    session: FakeSession
    databases: Databases

    def seen(self) -> list[str]:
        return texts_to(self.session, PERSON_ID)

    def admin_saw(self) -> list[str]:
        return texts_to(self.session, ADMIN_ID)

    async def user_id(self) -> uuid.UUID:
        async with self.databases.app.connect() as connection:
            user_id = await connection.scalar(
                select(users.c.user_id).where(users.c.telegram_user_id == PERSON_ID)
            )
        assert user_id is not None
        return user_id

    async def newcomer_notice(self) -> str:
        """The notice the admin should get about this conversation's person."""
        return replies.newcomer_notice("Tester", "tester", PERSON_ID, str(await self.user_id()))

    async def approve(self) -> None:
        user_id = await self.user_id()
        async with self.databases.app.begin() as connection:
            await decide(connection, user_id, approve=True)

    async def count(self, table: Any) -> int:
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(select(func.count()).select_from(table)) or 0


@asynccontextmanager
async def talk_to_bot(
    databases: Databases,
    files_dir: Path,
    operator: tuple[str | None, str | None] = (OPERATOR_NAME, OPERATOR_CONTACT),
) -> AsyncGenerator[Conversation]:
    settings = AvaSettings(
        caller_key=CALLER_KEY,
        master_key=MASTER_KEY,
        files_dir=files_dir,
        operator_name=operator[0],
        operator_contact=operator[1],
    )
    services = services_with(scripted_model({}, _answer_from_entries))
    ava = create_app(settings, databases.app, services)
    transport = httpx.ASGITransport(app=ava)
    async with httpx.AsyncClient(transport=transport, base_url="http://ava") as http:
        context = BotContext(AvaClient(http, CALLER_KEY), admin_telegram_id=ADMIN_ID)
        session = FakeSession()
        bot = Bot(FAKE_TOKEN, session=session)
        person = Person(build_dispatcher(context), bot, PERSON_ID, "Tester")
        yield Conversation(person, session, databases)


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        yield conversation


async def _accepted(talk: Conversation) -> Conversation:
    """/start shows the agreement (D35); the person taps "I agree"."""
    await talk.person.say("/start")
    await talk.person.tap(last_buttons(talk.session)[0])
    return talk


async def _approved(talk: Conversation) -> Conversation:
    await _accepted(talk)
    await talk.approve()
    return talk


async def test_a_newcomer_waits_and_only_the_admin_is_told(talk: Conversation) -> None:
    await _accepted(talk)
    await talk.person.say("kopi 35rb")
    assert talk.seen()[-3:] == [EN.waiting, EN.home_currency_question, EN.still_waiting]
    assert talk.admin_saw() == [await talk.newcomer_notice()]  # once, and to Arthur only
    assert await talk.count(ledger_entries) == 0


async def test_a_newcomer_who_keeps_writing_gets_silence_after_three_replies(
    talk: Conversation,
) -> None:
    await _accepted(talk)  # /start's agreement is the first of the three
    for text in ("halo", "halo?", "halo??"):
        await talk.person.say(text)
    assert talk.seen().count(EN.still_waiting) == 2  # the third "halo" gets nothing


async def test_help_lists_every_command_the_bot_answers(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("/help")
    for command, _ in EN.commands:
        assert f"/{command} " in talk.seen()[-1]


async def test_the_command_menu_is_the_same_list_in_every_language(talk: Conversation) -> None:
    bot = Bot(FAKE_TOKEN, session=talk.session)
    await publish_commands(bot)
    published = [method for method in talk.session.sent if isinstance(method, SetMyCommands)]
    names = [name for name, _ in EN.commands]
    assert [menu.language_code for menu in published] == [None, "id", "ja"]
    assert all([command.command for command in menu.commands] == names for menu in published)


async def test_every_menu_command_has_a_handler(talk: Conversation) -> None:
    await _approved(talk)
    for command, _ in EN.commands:
        before = len(talk.session.sent)
        await talk.person.say(f"/{command}")
        assert len(talk.session.sent) > before, command  # answered
        assert talk.seen()[-1] != EN.unreadable, command  # not read as an entry


async def test_an_approved_person_drafts_and_saves_an_entry(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("kopi 35rb")
    buttons = last_buttons(talk.session)
    assert await talk.count(ledger_entries) == 0  # nothing before the ✅
    await talk.person.tap(buttons[0])
    assert buttons[0].startswith("save:")
    assert is_saved_card(talk.seen()[-1], "Saved", "kopi", "Rp35.000", "Spent · Makan")
    assert await talk.count(ledger_entries) == 1


async def test_a_question_is_answered_without_citation_markers(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("kopi 35rb")
    await talk.person.tap(last_buttons(talk.session)[0])
    await talk.person.say("berapa pengeluaran kopi bulan ini?")
    final = talk.seen()[-1]
    assert final == "You have 1 entries."
    assert "[entry:" not in "".join(talk.seen())


async def test_a_photo_with_a_caption_is_attached_when_saved(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.send_photo(caption="struk indomaret 85rb")
    await talk.person.tap(last_buttons(talk.session)[0])
    assert is_saved_card(talk.seen()[-1], "Saved with the photo", "struk indomaret", "Rp85.000")
    assert await talk.count(attachments) == 1


async def test_a_photo_without_a_caption_is_asked_for_one(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.send_photo(caption=None)
    assert talk.seen()[-1] == EN.photo_needs_caption


async def test_the_amount_can_be_corrected_before_saving(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("kopi 35rb")
    await talk.person.tap(last_buttons(talk.session)[1])  # ✏️
    await talk.person.say("40rb")
    assert is_saved_card(talk.seen()[-1], "Saved", "kopi", "Rp40.000")


async def test_an_unclear_amount_offers_choices(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("kopi 25")
    choices = last_buttons(talk.session)
    await talk.person.tap(choices[1])
    assert [choice.rsplit(":", 1)[-1] for choice in choices[:2]] == ["25", "25000"]
    assert is_saved_card(talk.seen()[-1], "Saved", "kopi", "Rp25.000")


async def test_a_card_number_is_refused(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("bayar 50rb kartu 4111 1111 1111 1111")
    assert talk.seen()[-1] == EN.sensitive


async def test_deleting_stops_ava_and_undo_brings_it_back(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("/delete")
    await talk.person.tap("delete:yes")
    assert talk.seen()[-1].startswith("Yosan stopped using your data.")
    await talk.person.say("/undo")
    assert talk.seen()[-1] == EN.undone


async def _invite_token(databases: Databases) -> str:
    owner_id = await add_person(databases.app)
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        business_id = await create_business(connection, owner_id, "Warung", now)
        await decide_business(connection, business_id, approve=True)
        token = await create_invite(connection, owner_id, business_id, now)
    assert token is not None
    return token


async def test_an_invite_link_asks_to_join_and_tells_only_the_admin(talk: Conversation) -> None:
    token = await _invite_token(talk.databases)
    await talk.person.say(f"/start join_{token}")
    accept = last_buttons(talk.session)[0]
    assert (
        accept == f"terms:yes:{CURRENT_VERSION}:{token}"
    )  # the invite rides along with the agreement
    await talk.person.tap(accept)
    assert talk.seen()[-2:] == [EN.join_requested, EN.home_currency_question]
    assert talk.admin_saw() == [await talk.newcomer_notice(), replies.MEMBER_NOTICE]


async def test_a_broken_invite_link_is_explained(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("/start join_not-a-real-token")
    assert talk.seen()[-1] == EN.invite_invalid


def test_the_bot_holds_no_model_or_database_keys() -> None:
    assert set(BotSettings.model_fields) == {
        "telegram_bot_token",
        "admin_telegram_id",
        "ava_url",
        "caller_key",
        "web_url",  # an address for /web's link, not a secret
    }


async def test_the_bot_and_ava_agree_on_the_person(talk: Conversation) -> None:
    await _approved(talk)
    async with talk.databases.owner.connect() as connection:
        telegram_ids = (await connection.scalars(select(users.c.telegram_user_id))).all()
    assert telegram_ids == [PERSON_ID]  # one user, keyed by the Telegram id


def test_a_newcomer_without_a_username_is_still_named_in_the_notice() -> None:
    notice = replies.newcomer_notice("Sari", None, 42, "0000-ava-id")
    assert "Name: Sari" in notice and "Username: none" in notice
    assert "Telegram id: 42" in notice and "Yosan user id: 0000-ava-id" in notice


async def test_web_sends_an_approved_person_a_one_time_link_with_no_preview(
    talk: Conversation,
) -> None:
    await _approved(talk)
    await talk.person.say("/web")
    [link_message] = [
        method
        for method in talk.session.sent
        if isinstance(method, SendMessage) and "#signin=" in str(method.text)
    ]
    assert str(link_message.text).split("\n")[-1].startswith("http://127.0.0.1:8080/#signin=")
    preview = link_message.link_preview_options
    assert isinstance(preview, LinkPreviewOptions) and preview.is_disabled is True


async def test_web_gives_a_waiting_person_no_link(talk: Conversation) -> None:
    await _accepted(talk)
    await talk.person.say("/web")
    assert talk.seen()[-1] == EN.still_waiting


async def test_a_draft_s_category_can_be_changed_and_saves_it(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("nonton bareng 50rb")
    cats = next(data for data in last_buttons(talk.session) if data.startswith("cats:"))
    await talk.person.tap(cats)
    choices = last_buttons(talk.session)
    await talk.person.tap(next(data for data in choices if data.endswith(":Makan")))
    async with talk.databases.owner.connect() as connection:
        saved = await connection.scalar(select(ledger_entries.c.category))
    assert saved == "Makan"  # the person's choice over the word lists' Hiburan
    assert "cat:" in choices[0] and len(max(choices, key=len).encode()) <= 64  # Telegram's limit


async def test_new_starts_a_topic_in_the_persons_ask_thread(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("kopi 35rb")
    await talk.person.say("/new")
    assert talk.seen()[-1] == EN.new_topic
    async with talk.databases.owner.connect() as connection:
        kept = (
            await connection.execute(select(chat_messages.c.kind, chat_messages.c.channel))
        ).all()
    assert sorted(kept) == [("entry", "telegram"), ("topic", "telegram")]


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def test_a_draft_saved_already_says_so_on_save_or_drop(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("kopi 35rb")
    save, drop = _button(talk, "save:"), _button(talk, "drop:")
    await talk.person.tap(save)  # as if saved on the web first (D37)
    await talk.person.tap(save)
    assert has_in_order(talk.seen()[-1], "Already saved\n", "kopi", "Rp35.000")
    await talk.person.tap(drop)
    assert has_in_order(talk.seen()[-1], "Already saved\n", "kopi", "Rp35.000")


async def test_saving_a_draft_turned_down_already_says_so(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("kopi 35rb")
    save, drop = _button(talk, "save:"), _button(talk, "drop:")
    await talk.person.tap(drop)
    await talk.person.tap(save)
    assert talk.seen()[-1] == EN.already_discarded
