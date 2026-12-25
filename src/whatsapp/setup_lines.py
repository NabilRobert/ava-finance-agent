"""What WhatsApp says in the first setup (D43, first_setup.py), in Indonesian, English and
Japanese.

Telegram asks with buttons and four questions; the chat asks two, as numbered lists, so these
carry the typed form. The bot's own setup lines don't fit as they are: they count four
questions and point to the Account page, which a WhatsApp-only person can't reach. What both
chats share comes from elsewhere: the language names (bot/setup.py's LANGUAGE_NAMES), the
currency labels (the bot's rupiah_button and yen_button) and the closing welcome
(sign_up_lines.py). One record per language, every field filled.
"""

from dataclasses import dataclass
from typing import Final

from bot.language import Language


@dataclass(frozen=True)
class SetupLines:
    language_question: str  # the first question, under "you accepted"; the languages follow
    currency_question: str  # in the language just chosen; the currencies follow
    reply_hint: str  # {later}: under each numbered list
    off_list: str  # {number}: above the list again
    not_an_answer: str  # above the list again, for a message that's neither choice nor entry
    done: str  # {language} {currency}: above the welcome
    skipped: str  # after {later}, or when the answers couldn't be kept: above the welcome


ID: Final = SetupLines(
    language_question="Dua pertanyaan singkat dulu. Mau pakai bahasa apa?",
    currency_question=(
        "Biasanya belanja pakai mata uang apa? Jumlah tanpa tanda seperti *kopi 500* dibaca "
        "dalam mata uang ini."
    ),
    reply_hint="Balas dengan nomornya, atau *{later}* untuk memakai pilihan bawaan.",
    off_list="Tidak ada pilihan nomor {number}.",
    not_an_answer="Itu belum terbaca sebagai pilihan.",
    done="✅ Beres: {language}, {currency}.",
    skipped="Oke, Yosan memakai pilihan bawaan.",
)

EN: Final = SetupLines(
    language_question="Two quick questions first. Which language should I use?",
    currency_question=(
        "Which currency do you spend in? Plain amounts such as *kopi 500* are read in it."
    ),
    reply_hint="Reply with its number, or *{later}* to keep the defaults.",
    off_list="There's no choice {number}.",
    not_an_answer="I couldn't read that as a choice.",
    done="✅ All set: {language}, {currency}.",
    skipped="No problem: Yosan keeps its defaults.",
)

JA: Final = SetupLines(
    language_question="はじめに2つだけ質問します。何語で話しましょうか？",
    currency_question=(
        "普段使う通貨はどちらですか？*kopi 500* のような記号なしの金額はこの通貨で読みます。"
    ),
    reply_hint="番号で返信してください。初期設定のままにするなら *{later}*。",
    off_list="{number} 番の選択肢はありません。",
    not_an_answer="選択肢として読み取れませんでした。",
    done="✅ 設定できました：{language}、{currency}。",
    skipped="わかりました。Yosan は初期設定のままです。",
)

SETUP_LINES: Final[dict[Language, SetupLines]] = {"id": ID, "en": EN, "ja": JA}
