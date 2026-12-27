"""The Google Sheet on WhatsApp (D62, D120): its state, an update now, and disconnecting, typed
instead of tapped. The routes, the rules and most of the words are Telegram's /sheet.

- "sheet" shows the connected sheet's link and last update, or why Yosan stopped writing it.
  With none connected it sends a sign-in link that opens the web's Google Sheet page: the
  notice is accepted and the sheet connected there, not in the chat.
- "perbarui sheet" updates it now, or tries a lost or paused one again.
- "sheet mati" asks once, and "ya" within 10 minutes disconnects it.

They follow BOT_ASSETS_OPEN, as /sheet does (whatsapp/words.py: read_open_word).
"""

from ava_client.sheet import Sheet, SheetConnectionResponse, SheetStateAnswer
from bot.sheet_answers import disconnect_reply, refresh_reply, retry_text
from bot.sheet_cards import connected_message, lost_text
from bot.sheet_lines import SheetLines
from whatsapp.asset_state import DisconnectSheetQuestion
from whatsapp.context import CHANNEL
from whatsapp.formatting import as_whatsapp
from whatsapp.holding_drafts import AssetTurn
from whatsapp.sheet_lines import SHEET_LINES, WHATSAPP_SHEET_LINES
from whatsapp.web_link import sheet_page_link
from whatsapp.words import SHEET_WORDS, Word

SERVICE_UNAVAILABLE = 503  # Yosan has no Google key: the sheet is off on this server


def _lines(turn: AssetTurn) -> SheetLines:
    return SHEET_LINES[turn.voice.language]


def _sheet(turn: AssetTurn) -> Sheet:
    return Sheet(turn.context.client, CHANNEL)


async def answer_sheet_word(turn: AssetTurn, word: Word | None) -> list[str] | None:
    """The reply to one of the sheet's three words; None for anything else."""
    return await _answer(turn, word) if word in SHEET_WORDS else None


async def _answer(turn: AssetTurn, word: Word | None) -> list[str]:
    found = await _sheet(turn).state(turn.user_id)
    lines = _lines(turn)
    if found["http_status"] == SERVICE_UNAVAILABLE:
        return [lines.unavailable]
    if not found["assets_on"]:
        return [lines.assets_first]
    if word is Word.SHEET_OFF:
        return [lines.gone] if found["connection"] is None else _ask_to_disconnect(turn)
    if found["connection"] is None:
        return await _connect_on_web(turn)
    if word is Word.SHEET_UPDATE:
        return [await _update(turn, found["connection"])]
    return [_state_text(turn, found, found["connection"])]


async def answer_disconnect(turn: AssetTurn, word: Word | None) -> list[str] | None:
    """ "ya" disconnects and "batal" doesn't; any other message is read as usual."""
    if word is Word.CANCEL:
        return [_lines(turn).cancelled]
    if word is not Word.YES:
        return None
    frozen = turn.voice.bot.frozen
    return [await disconnect_reply(_sheet(turn), turn.user_id, _lines(turn), frozen)]


async def _connect_on_web(turn: AssetTurn) -> list[str]:
    """What the web shows depends on them: the notice first, or the walkthrough."""
    link, code = await sheet_page_link(turn.context, turn.user_id, turn.voice)
    return [f"{WHATSAPP_SHEET_LINES[turn.voice.language].connect_on_web}\n\n{link}", code]


def _ask_to_disconnect(turn: AssetTurn) -> list[str]:
    turn.ask(DisconnectSheetQuestion())
    voice = turn.voice
    go_on = turn.own.go_on.format(yes=voice.word(Word.YES), cancel=voice.word(Word.CANCEL))
    return [f"{_lines(turn).disconnect_question}\n\n{go_on}"]


async def _update(turn: AssetTurn, connection: SheetConnectionResponse) -> str:
    sheet, lines, frozen = _sheet(turn), _lines(turn), turn.voice.bot.frozen
    if connection["status"] == "connected":
        return await refresh_reply(sheet, turn.user_id, lines, frozen)
    return retry_text(await sheet.retry(turn.user_id), lines, turn.voice.language, frozen)


def _state_text(
    turn: AssetTurn, found: SheetStateAnswer, connection: SheetConnectionResponse
) -> str:
    """A lost sheet's text stands alone: word for word its notice, which is then not
    repeated under it (due_notices.py: without_repeats)."""
    lines, voice = _lines(turn), turn.voice
    if connection["status"] == "lost":
        return lost_text(connection["lost_reason"], lines)
    shown = as_whatsapp(
        connected_message(
            connection, found["time_zone"], lines, voice.language, turn.context.web_url
        )
    )
    own = WHATSAPP_SHEET_LINES[voice.language]
    hints = [own.off_hint.format(off=voice.word(Word.SHEET_OFF))]
    if connection["status"] == "connected":  # a paused one's text names the word itself
        hints.insert(0, own.update_hint.format(update=voice.word(Word.SHEET_UPDATE)))
    return f"{shown}\n\n{' '.join(hints)}"
