"""Receipt photos on WhatsApp (D69): the caption drafts the entry, the photo is fetched from
WAHA only once "ya" saves it, and a photo that can't be fetched leaves the entry saved."""

from sqlalchemy import Table, func, select

from ava.content.chat_tables import chat_messages
from ava.content.tables import attachments, entry_drafts, ledger_entries
from bot import replies
from whatsapp.lines import ID

from ..conftest import Databases
from ..support.ava_client import jpeg
from ..support.whatsapp_fixtures import photo_event, text_event
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import Talk, talk

RECEIPT = jpeg(400, 300)
# A contact card as WhatsApp sends it: someone else's name and number (invented).
CONTACT_CARD = "BEGIN:VCARD\nVERSION:3.0\nFN:Budi Contoh\nTEL;type=CELL:0812345678\nEND:VCARD"


async def _count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(table)) or 0


def _media_requests(chat: Talk) -> list[str]:
    paths = [request.url.path for request in chat.waha.requests]
    return [path for path in paths if "/messages/" in path or "/api/files/" in path]


async def test_a_captioned_photo_is_fetched_only_when_ya_saves_it(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.photo = RECEIPT
        [card] = await chat.send(photo_event(lid, "kopi 35rb", "image/jpeg"))
        assert _media_requests(chat) == []
        [saved] = await chat.say(lid, "ya")
    assert "*ya*" in card
    assert len(_media_requests(chat)) == 2  # the message's media url, then the file
    assert replies.LINES["id"].saved_with_photo_heading in saved
    assert await _count(databases, attachments) == 1


async def test_a_photo_dropped_with_batal_is_never_fetched(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.send(photo_event(lid, "kopi 35rb", "image/jpeg"))
        await chat.say(lid, "batal")
    assert _media_requests(chat) == []


async def test_a_photo_without_a_caption_asks_for_one(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.send(photo_event(lid, "", "image/jpeg"))
    assert heard == [replies.LINES["id"].photo_needs_caption]


async def test_a_photo_that_cannot_be_fetched_leaves_the_entry_saved_and_says_so(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.file_url = "http://elsewhere.example/photo.jpeg"  # not WAHA's own files
        await chat.send(photo_event(lid, "kopi 35rb", "image/jpeg"))
        saved, not_attached = await chat.say(lid, "ya")
    assert replies.LINES["id"].saved_heading in saved
    assert not_attached == ID.photo_not_attached.format(web="web")
    assert (await _count(databases, ledger_entries), await _count(databases, attachments)) == (1, 0)


async def test_a_whatsapp_only_person_is_not_sent_to_a_web_link_they_cannot_get(
    databases: Databases,
) -> None:
    """Bug 62: without Telegram, "web" gives no link yet, so the advice leaves it out, and
    still never says to send the photo again (it would record the spending twice)."""
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        chat.waha.file_url = "http://elsewhere.example/photo.jpeg"
        await chat.send(photo_event(lid, "kopi 35rb", "image/jpeg"))
        heard = await chat.say(lid, "ya")
    assert heard[-1] == ID.photo_not_attached_no_web


async def test_a_file_that_is_not_a_photo_gets_no_reply(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.send(photo_event(lid, "kopi 35rb", "application/pdf"))
    assert heard == []
    assert await _count(databases, ledger_entries) == 0


async def test_a_sticker_gets_no_reply_and_keeps_nothing(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.send(photo_event(lid, "", "image/webp"))
    assert heard == []
    assert await _count(databases, entry_drafts) == 0
    assert await _count(databases, chat_messages) == 0


async def test_a_contact_card_gets_no_reply_and_keeps_nothing(databases: Databases) -> None:
    """Kept, a card would put someone else's name and number in the person's Ask thread."""
    _, lid = await connected_person(databases.app)
    card = text_event(lid, CONTACT_CARD)
    card["payload"]["vCards"] = [CONTACT_CARD]
    async with talk(databases.app) as chat:
        heard = await chat.send(card)
    assert heard == []
    assert await _count(databases, entry_drafts) == 0
    assert await _count(databases, chat_messages) == 0
