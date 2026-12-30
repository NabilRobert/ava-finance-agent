"""The Telegram bot, end to end: a fake Telegram on one side, Ava on a test database on the other.

Slice 4's check: start → waiting → approved → draft → ✅ → ask → answer →
photo → deletion, with Arthur told about newcomers and nobody else.
"""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from aiogram import Bot
from aiogram.methods import SendMessage, SetMyCommands
from aiogram.types import InlineKeyboardMarkup, LinkPreviewOptions
from sqlalchemy import func, select

from ava.agreement import CURRENT_VERSION
from ava.content.chat_tables import chat_messages
from ava.content.tables import attachments, ledger_entries, users
from ava.metadata.vocabulary import ApprovalStatus
from ava.people.approvals import decide_business
from ava.people.businesses import create_business, create_invite
from bot import replies
from bot.app import publish_commands
from bot.lines_en import EN
from bot.settings import BotSettings

from ..conftest import Databases
from ..support.ava_client import add_person
from ..support.bot_conversation import (
    PERSON_ID,
    Conversation,
    has_in_order,
    is_saved_card,
    talk_to_bot,
)
from ..support.fake_telegram import FAKE_TOKEN, last_buttons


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
    await talk.set_up()
    return talk


async def test_a_newcomer_is_let_in_at_once_and_only_the_admin_is_told(
    talk: Conversation,
) -> None:
    await _accepted(talk)
    await talk.person.say("kopi 35rb")
    assert EN.still_waiting not in talk.seen()
    assert talk.admin_saw() == [await talk.newcomer_notice()]  # once, and to the admin only


async def test_someone_who_keeps_writing_without_accepting_gets_silence_after_three_replies(
    talk: Conversation,
) -> None:
    await talk.person.say("/start")  # the first of the three agreements shown
    for text in ("halo", "halo?", "halo??"):
        await talk.person.say(text)
    agreements = [text for text in talk.seen() if text.startswith("Before we start")]
    assert len(agreements) == 3  # the third "halo" gets nothing


async def test_help_lists_every_command_the_bot_answers(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("/help")
    for command, _ in EN.commands:
        assert f"/{command} " in talk.seen()[-1]


@pytest.mark.usefixtures("japanese_on")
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


async def test_a_photo_whose_caption_is_no_entry_is_asked_which_entry_it_belongs_to(
    talk: Conversation,
) -> None:
    """Bug 131's way out: a photo is never dropped without a word, on either channel."""
    await _approved(talk)
    before = len(talk.seen())
    await talk.person.send_photo(caption="save")
    assert talk.seen()[before:] == [EN.photo_needs_caption]


async def _saved_entries(talk: Conversation) -> int:
    async with talk.databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.count()).select_from(ledger_entries)) or 0)


async def test_a_corrected_amount_comes_back_to_be_confirmed(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("kopi 35rb")
    await talk.person.tap(last_buttons(talk.session)[1])  # ✏️
    await talk.person.say("40rb")
    assert "Rp40.000" in talk.seen()[-1] and not is_saved_card(talk.seen()[-1], "Saved")
    assert await _saved_entries(talk) == 0
    await talk.person.tap(last_buttons(talk.session)[0])  # ✅ on the changed draft
    assert is_saved_card(talk.seen()[-1], "Saved", "kopi", "Rp40.000")


async def test_an_unclear_amount_offers_choices(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("kopi 25")
    choices = last_buttons(talk.session)
    await talk.person.tap(choices[1])
    assert [choice.rsplit(":", 1)[-1] for choice in choices[:2]] == ["25", "25000"]
    assert "Rp25.000" in talk.seen()[-1] and await _saved_entries(talk) == 0  # asks again
    await talk.person.tap(last_buttons(talk.session)[0])  # ✅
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
        business_id = await create_business(
            connection, owner_id, "Warung", now, ApprovalStatus.PENDING
        )
        await decide_business(connection, business_id, approve=True)
        token = await create_invite(connection, owner_id, business_id, now)
    assert token is not None
    return token


async def test_an_invite_link_asks_to_join_and_the_admin_hears_only_of_the_newcomer(
    talk: Conversation,
) -> None:
    token = await _invite_token(talk.databases)
    await talk.person.say(f"/start join_{token}")
    accept = last_buttons(talk.session)[0]
    assert (
        accept == f"terms:yes:{CURRENT_VERSION}:{token}"
    )  # the invite rides along with the agreement
    await talk.person.tap(accept)
    assert talk.seen()[-1] == EN.join_requested
    # The owner decides on the joiner (bot/decisions.py); this owner has no Telegram.
    assert talk.admin_saw() == [await talk.newcomer_notice()]


async def test_a_broken_invite_link_is_explained(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("/start join_not-a-real-token")
    assert talk.seen()[-1] == EN.invite_invalid


async def test_an_invite_into_a_business_made_after_plans_started_says_it_is_not_open(
    databases: Databases, tmp_path: Path
) -> None:
    """The link was made before the start day was set (D131): joining is refused, in words
    that name no price and no plan."""
    async with talk_to_bot(databases, tmp_path, is_paying=True) as talk:
        await _approved(talk)
        token = await _invite_token(databases)
        await talk.person.say(f"/start join_{token}")
        assert talk.seen()[-1] == EN.invites_off


def test_the_bot_holds_no_model_or_database_keys() -> None:
    assert set(BotSettings.model_fields) == {
        "telegram_bot_token",
        "admin_telegram_id",
        "ava_url",
        "caller_key",
        "admin_key",  # only for the admin's own taps: Block, a new business (D78, D79)
        "web_url",  # an address for /web's link, not a secret
        "assets_open",  # the release switch for /aset (BOT_ASSETS_OPEN), not a secret
        "reports_on",  # the switch for /lapor (REPORTS_ON, D98), not a secret
        "support_email",  # the agreement's public contact (AVA_OPERATOR_CONTACT), not a secret
        "plans_start_on",  # the day plans start (PLANS_START_ON, D129), not a secret
        "replies_per_second",  # the reply cap's numbers (D67), not secrets
        "replies_per_chat_second",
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


async def _web_link_message(talk: Conversation) -> SendMessage:
    await _approved(talk)
    await talk.person.say("/web")
    [link_message] = [
        method
        for method in talk.session.sent
        if isinstance(method, SendMessage) and "#signin=" in str(method.text)
    ]
    return link_message


async def test_web_sends_an_approved_person_a_one_time_link_with_no_preview(
    talk: Conversation,
) -> None:
    link_message = await _web_link_message(talk)
    lines = str(link_message.text).split("\n")
    assert any(line.startswith("http://127.0.0.1:8080/#signin=") for line in lines)
    preview = link_message.link_preview_options
    assert isinstance(preview, LinkPreviewOptions) and preview.is_disabled is True


async def test_the_web_link_comes_with_its_code_and_a_copy_button(talk: Conversation) -> None:
    link_message = await _web_link_message(talk)
    code = str(link_message.text).rsplit(" ", 1)[-1]
    assert isinstance(link_message.reply_markup, InlineKeyboardMarkup)
    [[button]] = link_message.reply_markup.inline_keyboard
    assert code.isdigit() and len(code) == 6
    assert button.copy_text is not None and button.copy_text.text == code


async def test_the_web_link_message_cannot_be_forwarded(talk: Conversation) -> None:
    link_message = await _web_link_message(talk)
    assert link_message.protect_content is True


async def test_a_changed_category_is_confirmed_before_it_is_saved(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("nonton bareng 50rb")
    cats = next(data for data in last_buttons(talk.session) if data.startswith("cats:"))
    await talk.person.tap(cats)
    choices = last_buttons(talk.session)
    await talk.person.tap(next(data for data in choices if data.endswith(":Makan")))
    assert "Makan" in talk.seen()[-1] and await _saved_entries(talk) == 0
    await talk.person.tap(last_buttons(talk.session)[0])  # ✅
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
