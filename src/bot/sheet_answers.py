"""What updating, retrying or disconnecting a Google Sheet comes to, in words, for both chats
(D62, D120): Telegram's buttons (bot/sheet_manage.py) and WhatsApp's typed words
(whatsapp/sheet.py) call the same routes and say the same thing about each answer.

`lines` are the chat's own: WhatsApp's name typed words where Telegram's name buttons.
`frozen` is the one line someone paused hears (D102).
"""

from ava_client.sheet import Sheet, SheetRetryAnswer
from bot.frozen import InChat, read_frozen
from bot.sheet_cards import lost_text
from bot.sheet_lines import SheetLines
from bot.sheet_walk_lines import WALK_LINES

OK = 200
TOO_MANY_REQUESTS = 429


async def refresh_reply(sheet: Sheet, user_id: str, lines: SheetLines, chat: InChat) -> str:
    """One update now, at most one a minute; `lines.refreshing` only when it is under way."""
    answer = await sheet.refresh(user_id)
    if answer["http_status"] == OK:
        return lines.refreshing
    if answer["http_status"] == TOO_MANY_REQUESTS:
        return lines.refreshed_recently
    frozen = read_frozen(answer)
    if frozen is not None:
        return frozen.line(chat)
    if await _is_paused(sheet, user_id):  # asked for before it was paused
        return lines.paused
    return lines.gone


async def _is_paused(sheet: Sheet, user_id: str) -> bool:
    connection = (await sheet.state(user_id)).get("connection")
    return connection is not None and connection.get("status") == "paused"


def retry_text(answer: SheetRetryAnswer, lines: SheetLines, chat: InChat) -> str:
    """What one write to a lost or paused sheet came to: back, or what's still wrong."""
    status = answer.get("status")
    if status == "connected":
        return lines.back
    if status == "paused":
        return lines.still_paused
    if answer.get("problem") == "google_busy":
        return WALK_LINES[chat.language].refused["google_busy"]
    if status == "problem":
        reason = "forbidden" if answer.get("problem") == "viewer_only" else "not_found"
        return lost_text(reason, lines)
    frozen = read_frozen(answer)
    return lines.gone if frozen is None else frozen.line(chat)


async def disconnect_reply(sheet: Sheet, user_id: str, lines: SheetLines, chat: InChat) -> str:
    """Switches the sheet off, under the notice version the person is on."""
    found = await sheet.state(user_id)
    answer = await sheet.switch(user_id, False, int(found.get("notice_version", 1)))
    if answer["http_status"] == OK:
        return lines.disconnected
    # Still connected: saying "disconnected" would be untrue.
    frozen = read_frozen(answer)
    return lines.gone if frozen is None else frozen.line(chat)
