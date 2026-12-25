"""What WhatsApp says in the first setup (D43, first_setup.py), in Indonesian, English and
Japanese.

Telegram asks with buttons and four questions; the chat asks three (not the summary's
time), as numbered lists, so these carry the typed form. The bot's own setup lines don't fit
as they are: they count four questions and point to the Account page, which a WhatsApp-only
person can't reach. What both chats share comes from elsewhere: the language names
(bot/setup.py's LANGUAGE_NAMES), the currency labels (the bot's rupiah_button and
yen_button), the time zone codes (bot/setup.py's TIME_ZONE_CODES) and the closing welcome
(sign_up_lines.py). One record per language, every field filled.
"""

from dataclasses import dataclass
from typing import Final

from bot.language import Language


@dataclass(frozen=True)
class SetupLines:
    language_question: str  # {count}: how many questions; under "you accepted"; languages follow
    currency_question: str  # in the language just chosen; the currencies follow
    zone_question: str  # {default}: the zone the currency points to; the zones follow
    zone_cities: dict[str, str]  # per bot/setup.py TIME_ZONE_CODES: the city in its label
    reply_hint: str  # {later}: under each numbered list
    off_list: str  # {number}: above the list again
    not_an_answer: str  # above the list again, for a message that's neither choice nor entry
    done: str  # {language} {currency} {zone}: above the welcome
    skipped: str  # after {later}, or when the answers couldn't be kept: above the welcome


ID: Final = SetupLines(
    language_question="Ada {count} pertanyaan singkat dulu. Mau pakai bahasa apa?",
    currency_question=(
        "Biasanya belanja pakai mata uang apa? Jumlah tanpa tanda seperti *kopi 500* dibaca "
        "dalam mata uang ini."
    ),
    zone_question="Kamu di zona waktu mana? (bawaan: {default})",
    zone_cities={"WIB": "Jakarta", "WITA": "Makassar", "WIT": "Jayapura", "JST": "Tokyo"},
    reply_hint="Balas dengan nomornya, atau *{later}* untuk memakai pilihan bawaan.",
    off_list="Tidak ada pilihan nomor {number}.",
    not_an_answer="Itu belum terbaca sebagai pilihan.",
    done="✅ Beres: {language}, {currency}, {zone}.",
    skipped="Oke, Yosan memakai pilihan bawaan.",
)

EN: Final = SetupLines(
    language_question="{count} quick questions first. Which language should I use?",
    currency_question=(
        "Which currency do you spend in? Plain amounts such as *kopi 500* are read in it."
    ),
    zone_question="Which time zone are you in? (default: {default})",
    zone_cities={"WIB": "Jakarta", "WITA": "Makassar", "WIT": "Jayapura", "JST": "Tokyo"},
    reply_hint="Reply with its number, or *{later}* to keep the defaults.",
    off_list="There's no choice {number}.",
    not_an_answer="I couldn't read that as a choice.",
    done="✅ All set: {language}, {currency}, {zone}.",
    skipped="No problem: Yosan keeps its defaults.",
)

JA: Final = SetupLines(
    language_question="はじめに{count}つだけ質問します。何語で話しましょうか？",
    currency_question=(
        "普段使う通貨はどちらですか？*kopi 500* のような記号なしの金額はこの通貨で読みます。"
    ),
    zone_question="どのタイムゾーンにいますか？（初期設定：{default}）",
    zone_cities={"WIB": "ジャカルタ", "WITA": "マカッサル", "WIT": "ジャヤプラ", "JST": "東京"},
    reply_hint="番号で返信してください。初期設定のままにするなら *{later}*。",
    off_list="{number} 番の選択肢はありません。",
    not_an_answer="選択肢として読み取れませんでした。",
    done="✅ 設定できました：{language}、{currency}、{zone}。",
    skipped="わかりました。Yosan は初期設定のままです。",
)

SETUP_LINES: Final[dict[Language, SetupLines]] = {"id": ID, "en": EN, "ja": JA}
