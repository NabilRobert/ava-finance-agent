"""The tips under a saved entry (D152), in each language, for both chats.

Ava picks the tip (ava/entries/chat_tips.py); this gives its words. `{word}` is the chat's
own word for the thing ("/web" on Telegram, "web" on WhatsApp), which each chat fills in
from its own word table (bot/save_tips.py, whatsapp/save_tips.py), so a tip never names a
word the chat doesn't read.
"""

from typing import Final

from ava.entries.chat_tip_kinds import ChatTip
from bot.language import Language

TIP_INTRO: Final[dict[Language, str]] = {
    "id": "Tahukah kamu?",
    "en": "Did you know?",
    "ja": "ヒント:",
}

# An entry for another day, as the person would type it: tests check each one saves for
# yesterday (tests/bot/test_tip_lines.py). None in Japanese: "昨日" isn't read as a day
# yet (ava/parsing/dates.py: DAYS_BACK), so the chats don't offer that tip in Japanese.
ANOTHER_DAY_EXAMPLES: Final[dict[Language, str]] = {
    "id": "kemarin kopi 20rb",
    "en": "yesterday coffee 20k",
}


# Assets and the sheet wait for BOT_ASSETS_OPEN, reports for REPORTS_ON, in both chats.
ASSET_TIPS: Final = frozenset({ChatTip.ASSETS, ChatTip.SHEET})


def can_show(tip: ChatTip, language: Language) -> bool:
    """Whether the tip's words work in this language."""
    return tip is not ChatTip.ANOTHER_DAY or language in ANOTHER_DAY_EXAMPLES


def chat_offers(language: Language, is_assets_open: bool, is_reports_on: bool) -> list[str]:
    """The tips a chat can show, as its confirm sends them."""
    offered: list[str] = []
    for tip in ChatTip:
        if not can_show(tip, language):
            continue
        if tip in ASSET_TIPS and not is_assets_open:
            continue
        if tip is ChatTip.REPORT and not is_reports_on:
            continue
        offered.append(str(tip))
    return offered


TIP_LINES: Final[dict[Language, dict[ChatTip, str]]] = {
    "id": {
        ChatTip.WEB: "Kirim “{word}” untuk membuka dasbormu.",
        ChatTip.THIS_MONTH: "Tanya “{word}” untuk melihat pengeluaran bulan ini.",
        ChatTip.LEFT: "Tanya “{word}” untuk melihat sisa uangmu bulan ini.",
        ChatTip.BY_CATEGORY: "Tanya “{word}” untuk melihat pengeluaran per kategori.",
        ChatTip.ANOTHER_DAY: "Lupa mencatat? Tulis harinya di depan, misalnya “{word}”.",
        ChatTip.RECEIPT_PHOTO: "Kirim foto struk dengan keterangannya, dan fotonya ikut tersimpan.",
        ChatTip.CHANGE_CATEGORY: (
            "Kategori kurang pas? Ganti dengan “{word}” sebelum menyimpan; Yosan akan mengingatnya."
        ),
        ChatTip.DAILY_SUMMARY: "Mau ringkasan harian? Kirim “{word}”.",
        ChatTip.ASSETS: "Catat juga apa yang kamu miliki: kirim “{word}”.",
        ChatTip.SHEET: "Mau catatanmu di Google Sheet? Kirim “{word}”.",
        ChatTip.REPORT: "Ada masalah atau ide? Kirim “{word}”.",
        ChatTip.HELP: "Lihat semua yang bisa Yosan lakukan: kirim “{word}”.",
    },
    "en": {
        ChatTip.WEB: "Send “{word}” to open your dashboard.",
        ChatTip.THIS_MONTH: "Ask “{word}” to see this month's spending.",
        ChatTip.LEFT: "Ask “{word}” to see what's left this month.",
        ChatTip.BY_CATEGORY: "Ask “{word}” to see your spending by category.",
        ChatTip.ANOTHER_DAY: "Forgot one? Put the day first, like “{word}”.",
        ChatTip.RECEIPT_PHOTO: "Send a receipt photo with a caption, and the photo is kept too.",
        ChatTip.CHANGE_CATEGORY: (
            "Wrong category? Change it with “{word}” before saving, and Yosan remembers it."
        ),
        ChatTip.DAILY_SUMMARY: "Want a daily summary? Send “{word}”.",
        ChatTip.ASSETS: "Keep track of what you own too: send “{word}”.",
        ChatTip.SHEET: "Want your entries in a Google Sheet? Send “{word}”.",
        ChatTip.REPORT: "A problem or an idea? Send “{word}”.",
        ChatTip.HELP: "See everything Yosan can do: send “{word}”.",
    },
    "ja": {
        ChatTip.WEB: "「{word}」と送るとダッシュボードが開きます。",
        ChatTip.THIS_MONTH: "「{word}」と聞くと今月の支出がわかります。",
        ChatTip.LEFT: "「{word}」と聞くと今月の残りがわかります。",
        ChatTip.BY_CATEGORY: "「{word}」と聞くとカテゴリ別の支出がわかります。",
        ChatTip.ANOTHER_DAY: "書き忘れたら、日を先に書いてください。例:「{word}」",
        ChatTip.RECEIPT_PHOTO: "レシートの写真に説明を添えて送ると、写真も一緒に保存されます。",
        ChatTip.CHANGE_CATEGORY: (
            "カテゴリが違うときは、保存の前に「{word}」で変えられます。Yosanが覚えます。"
        ),
        ChatTip.DAILY_SUMMARY: "毎日のまとめが欲しいときは「{word}」と送ってください。",
        ChatTip.ASSETS: "持っているものも記録できます。「{word}」と送ってください。",
        ChatTip.SHEET: "記録をGoogleスプレッドシートにも残すには「{word}」と送ってください。",
        ChatTip.REPORT: "問題やアイデアがあれば「{word}」と送ってください。",
        ChatTip.HELP: "Yosanでできることは「{word}」で確認できます。",
    },
}


def tip_line(tip: ChatTip, language: Language, word: str) -> str:
    """The tip as it goes under the saved card: "Tahukah kamu? Kirim “/web” ..."."""
    return f"{TIP_INTRO[language]} {TIP_LINES[language][tip].format(word=word)}"
