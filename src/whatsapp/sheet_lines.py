"""What WhatsApp says about the Google Sheet (D120), in Indonesian, English and Japanese.

Most of it is Telegram's (bot/sheet_lines.py). `SHEET_LINES` is that record with the three
lines that tell people to tap a button naming WhatsApp's typed words instead, so anything
that takes Telegram's lines takes these. `WHATSAPP_SHEET_LINES` is what only WhatsApp says.
"""

from dataclasses import dataclass, replace
from typing import Final

from bot.language import Language
from bot.sheet_lines import SHEET_LINES as TELEGRAM_LINES
from bot.sheet_lines import SheetLines
from whatsapp.words import Word, shown


@dataclass(frozen=True)
class WhatsAppSheetLines:
    connect_on_web: str  # above the sign-in link that opens the sheet's page
    update_hint: str  # {update}: under a connected sheet
    off_hint: str  # {off}: under a connected or paused sheet


ID: Final = WhatsAppSheetLines(
    connect_on_web=(
        "Google Sheet kamu belum tersambung. Cara menyambungkannya ada di web, langkah demi "
        "langkah."
    ),
    update_hint="Kirim *{update}* untuk memperbarui sekarang.",
    off_hint="Kirim *{off}* untuk memutuskan sheet.",
)
EN: Final = WhatsAppSheetLines(
    connect_on_web=(
        "Your Google Sheet isn't connected yet. The web shows how to connect it, step by step."
    ),
    update_hint="Send *{update}* to update it now.",
    off_hint="Send *{off}* to disconnect the sheet.",
)
JA: Final = WhatsAppSheetLines(
    connect_on_web=(
        "Googleスプレッドシートはまだつながっていません。つなぎ方はウェブで順番に案内します。"
    ),
    update_hint="今すぐ更新するには *{update}* と送ってください。",
    off_hint="シートを切断するには *{off}* と送ってください。",
)
WHATSAPP_SHEET_LINES: Final[dict[Language, WhatsAppSheetLines]] = {"id": ID, "en": EN, "ja": JA}


def _with_words(
    language: Language, paused: str, lost_not_found: str, lost_forbidden: str
) -> SheetLines:
    """Telegram's lines with these three, their {update}, {off} and {web} filled in."""
    words = {
        "update": shown(Word.SHEET_UPDATE, language),
        "off": shown(Word.SHEET_OFF, language),
        "web": shown(Word.WEB, language),
    }
    return replace(
        TELEGRAM_LINES[language],
        paused=paused.format(**words),
        lost_not_found=lost_not_found.format(**words),
        lost_forbidden=lost_forbidden.format(**words),
    )


SHEET_LINES: Final[dict[Language, SheetLines]] = {
    "id": _with_words(
        "id",
        paused=(
            "Yosan tidak bisa memperbarui sheet kamu. Kami sudah diberi tahu; kamu bisa kirim "
            "*{update}* untuk mencoba lagi."
        ),
        lost_not_found=(
            "Yosan tidak bisa membuka sheet kamu lagi. Mungkin sudah dihapus atau tidak "
            "dibagikan lagi. Bagikan lagi sebagai Editor lalu kirim *{update}*, atau sambungkan "
            "sheet baru di halaman Google Sheet di web (*{web}*). Untuk memutuskannya, kirim "
            "*{off}*."
        ),
        lost_forbidden=(
            "Yosan tidak bisa menulis ke sheet kamu lagi: sheet dibagikan sebagai Viewer. Ubah "
            "lagi ke Editor lalu kirim *{update}*, atau sambungkan sheet baru di halaman Google "
            "Sheet di web (*{web}*). Untuk memutuskannya, kirim *{off}*."
        ),
    ),
    "en": _with_words(
        "en",
        paused=(
            "Yosan couldn't update your sheet. We've been told; you can send *{update}* to try "
            "again."
        ),
        lost_not_found=(
            "Yosan can't open your sheet any more. It may have been deleted or unshared. Share "
            "it again as Editor and send *{update}*, or connect a new one on the web's Google "
            "Sheet page (*{web}*). To disconnect it, send *{off}*."
        ),
        lost_forbidden=(
            "Yosan can't write to your sheet any more: it's shared as Viewer. Change it back to "
            "Editor and send *{update}*, or connect a new one on the web's Google Sheet page "
            "(*{web}*). To disconnect it, send *{off}*."
        ),
    ),
    "ja": _with_words(
        "ja",
        paused=(
            "Yosanはあなたのシートを更新できませんでした。担当者に連絡済みです。"
            "もう一度試すには *{update}* と送ってください。"
        ),
        lost_not_found=(
            "Yosanはあなたのシートを開けなくなりました。削除されたか、共有が外された可能性が"
            "あります。編集者としてもう一度共有して *{update}* と送るか、ウェブ（*{web}*）の"
            "Googleスプレッドシートのページで新しいシートをつないでください。"
            "切断するには *{off}* と送ってください。"
        ),
        lost_forbidden=(
            "Yosanはあなたのシートに書き込めなくなりました。閲覧者として共有されています。"
            "編集者に戻して *{update}* と送るか、ウェブ（*{web}*）の"
            "Googleスプレッドシートのページで新しいシートをつないでください。"
            "切断するには *{off}* と送ってください。"
        ),
    ),
}
