"""Entries on WhatsApp (D69): the same draft card as Telegram, then typed words decide.
Nothing is saved without "ya"; a saved entry says it came from WhatsApp (D63)."""

from sqlalchemy import Row, func, select

from ava.content.tables import entry_drafts, ledger_entries
from ava.metadata.tables import request_channels, requests
from bot import replies
from whatsapp.lines import ID
from whatsapp.sign_up_lines import ID as SIGN_UP_ID

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk


async def _entries(databases: Databases) -> list[Row[int, str]]:
    async with databases.owner.connect() as connection:
        query = select(ledger_entries.c.amount_minor, ledger_entries.c.source)
        return list(await connection.execute(query))


async def test_an_entry_shows_its_card_with_the_typed_words_and_saves_on_ya(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [card] = await chat.say(lid, "kopi 35rb")
        assert await _entries(databases) == []
        [saved] = await chat.say(lid, "ya")
    assert "*ya*" in card and "*ubah*" in card and "*batal*" in card
    assert replies.LINES["id"].saved_heading in saved
    assert [tuple(row) for row in await _entries(databases)] == [(35000, "whatsapp")]


async def test_batal_drops_the_draft_and_saves_nothing(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        [dropped] = await chat.say(lid, "batal")
        after = await chat.say(lid, "ya")
    assert replies.LINES["id"].not_saved_heading in dropped
    assert after == [ID.nothing_open]
    assert await _entries(databases) == []


async def test_ubah_drops_the_draft_and_asks_for_the_entry_again(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        assert await chat.say(lid, "ubah") == [ID.write_again]
    async with databases.owner.connect() as connection:
        drafts_left = await connection.scalar(select(func.count()).select_from(entry_drafts))
    assert drafts_left == 0


async def test_ya_with_no_draft_waiting_says_so(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        assert await chat.say(lid, "ya") == [ID.nothing_open]


async def test_a_new_entry_replaces_the_one_waiting_and_ya_saves_the_newest(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "bensin 50rb")
        await chat.say(lid, "ya")
    assert [row.amount_minor for row in await _entries(databases)] == [50000]


async def test_an_unclear_amount_lists_the_choices_and_a_number_picks_one(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [choices] = await chat.say(lid, "kopi 25")
        [picked] = await chat.say(lid, "2")
        await chat.say(lid, "ya")
    assert ID.pick_amount in choices and "1. " in choices and "2. " in choices
    assert "*ya*" in picked
    assert [row.amount_minor for row in await _entries(databases)] == [25000]


async def test_a_small_number_past_the_choices_asks_again_instead_of_drafting(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [choices] = await chat.say(lid, "kopi 25")
        [asked_again] = await chat.say(lid, "3")
        await chat.say(lid, "2")
        await chat.say(lid, "ya")
    assert asked_again.startswith(ID.pick_amount) and choices.endswith(asked_again)
    assert [row.amount_minor for row in await _entries(databases)] == [25000]


async def test_a_large_number_while_choosing_is_a_new_amount_asked_its_name(
    databases: Databases,
) -> None:
    """A new entry, not a pick; being only an amount, it asks what it was for (D112)."""
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 25")
        [asked] = await chat.say(lid, "30000")
    assert asked.startswith("30000 untuk apa?") and ID.pick_amount not in asked


async def test_a_small_number_with_no_choices_open_is_not_taken_as_one(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        heard = await chat.say(lid, "7")
    assert heard and all(heard)


async def test_help_lists_the_typed_words_in_the_persons_language(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [help_text] = await chat.say(lid, "bantuan")
    words = ID.help.format(yes="ya", edit="ubah", cancel="batal")
    leave = SIGN_UP_ID.help_leave.format(delete="hapus data", summary_off="ringkasan mati")
    assert help_text == "\n".join((words, leave, ID.help_web.format(web="web")))


async def test_help_says_the_web_needs_telegram_for_someone_it_cannot_give_a_link(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, "bantuan")  # a WhatsApp-only first message: summary first
    words = ID.help.format(yes="ya", edit="ubah", cancel="batal")
    leave = SIGN_UP_ID.help_leave.format(delete="hapus data", summary_off="ringkasan mati")
    assert heard[-1] == "\n".join((words, leave, SIGN_UP_ID.help_no_web))


async def test_the_requests_a_whatsapp_entry_starts_are_tagged_whatsapp(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ya")
    async with databases.owner.connect() as connection:
        joined = requests.join(request_channels)
        rows = await connection.execute(
            select(requests.c.kind, request_channels.c.channel).select_from(joined)
        )
        tagged = {(str(kind), str(channel)) for kind, channel in rows}
    assert tagged == {("draft", "whatsapp"), ("confirm", "whatsapp")}
