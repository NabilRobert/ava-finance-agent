"""The agreement on Telegram (D35): a summary, Accept and Decline, and a link to the full text.

Shown to anyone who hasn't accepted the newest version that needs it, before the
bot does anything else. Nothing about a newcomer is kept until they tap Accept.
The summary follows the language of the person's Telegram (bot/language.py):
Indonesian, Japanese, or English otherwise. The full text is the web app's public
`/terms` page. The Indonesian uses the formal "Anda", like the agreement itself, and
the Japanese the polite form.
"""

import httpx
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
    User,
)
from aiogram.utils.formatting import Bold, Text

from ava_client import AvaClient
from bot.button_data import AcceptTerms, AcceptTermsToJoin, DeclineTerms
from bot.cell import sendable
from bot.language import Language, language_of

# Button data: "terms:yes:<version>" or "terms:yes:<version>:<invite token>", and "terms:no".
# An invite opened before accepting rides along, so accepting can still join the business.

SUMMARY = {
    "id": (
        "Sebelum mulai, mohon setujui ketentuan dan pemberitahuan privasi Yosan "
        "(versi {version}):\n"
        "• Yosan menyimpan transaksi yang Anda simpan, foto struk (terenkripsi, hanya untuk "
        "Anda), serta ID dan nama Telegram Anda.\n"
        "• Pertanyaan Anda dan transaksi yang dipakai untuk menjawabnya dikirim ke SumoPod "
        "(model AI), mungkin di luar Indonesia. Foto tidak pernah.\n"
        "• Untuk memperbaiki masalah, pengelola bisa melihat pesan Anda, balasan Yosan, dan "
        "transaksi Anda di halaman admin. Foto dan berkas tidak.\n"
        "• Yosan bukan nasihat keuangan dan bisa keliru.\n"
        "• Jangan kirim PIN, kata sandi, OTP, atau nomor kartu. Yang Anda kirim menjadi "
        "tanggung jawab Anda.\n"
        "• Anda bisa menghapus semuanya kapan saja dengan /delete.\n"
        "• Anda minimal berusia 18 tahun, atau mendapat izin orang tua atau wali.\n\n"
        "Baca selengkapnya: {url}"
    ),
    "en": (
        "Before we start, please accept Yosan's terms and privacy notice (version {version}):\n"
        "• Yosan keeps the entries you save, receipt photos (encrypted, only for you) and "
        "your Telegram id and name.\n"
        "• Your questions and the entries used to answer them go to SumoPod (an AI model), "
        "possibly outside Indonesia. Photos never do.\n"
        "• To fix problems, the operator can see your messages, Yosan's replies and your "
        "entries on the admin page. Not your photos or files.\n"
        "• Yosan isn't financial advice and can be wrong.\n"
        "• Don't send PINs, passwords, OTP codes or card numbers. What you send is your "
        "responsibility.\n"
        "• You can delete everything at any time with /delete.\n"
        "• You're 18 or older, or have a parent's or guardian's consent.\n\n"
        "Read it in full: {url}"
    ),
    "ja": (
        "はじめる前に、Yosan の利用規約とプライバシーに関するお知らせ（バージョン{version}）に"
        "同意してください。\n"
        "• Yosan は、あなたが保存した記録、レシートの写真（暗号化され、あなたにだけ表示）、"
        "Telegram の ID と名前を保管します。\n"
        "• 質問と、その回答に使う記録は SumoPod（AI モデル）に送られ、インドネシア国外で"
        "処理されることがあります。写真が送られることはありません。\n"
        "• 問題を直すため、運営者は管理画面であなたのメッセージ、Yosan の返信、記録を見ることが"
        "あります。写真とファイルは含まれません。\n"
        "• Yosan は金融に関する助言ではなく、誤ることもあります。\n"
        "• PIN、パスワード、OTP、カード番号は送らないでください。送ったものはあなたの責任です。\n"
        "• /delete でいつでもすべてを削除できます。\n"
        "• 18歳以上であるか、親または保護者の同意を得ている必要があります。\n"
        "• 正本はインドネシア語版です。\n\n"
        "全文はこちら：{url}"
    ),
}
BUTTONS = {
    "id": ("✅ Setuju", "Tidak setuju"),
    "en": ("✅ I agree", "I don't agree"),
    "ja": ("✅ 同意する", "同意しない"),
}
ACCEPTED = {
    "id": "✅ Anda menyetujui versi {version}.",
    "en": "✅ You accepted version {version}.",
    "ja": "✅ バージョン{version}に同意しました。",
}
DECLINED_NEWCOMER = {
    "id": "Baik, tidak ada yang disimpan. Yosan tidak bisa dipakai tanpa persetujuan ini. "
    "Kirim /start jika Anda berubah pikiran.",
    "en": "Okay, nothing was kept. Yosan can't be used without this agreement. "
    "Send /start if you change your mind.",
    "ja": "わかりました。何も保管していません。この規約に同意しないと Yosan は使えません。"
    "気が変わったら /start を送ってください。",
}
DECLINED_USER = {
    "id": "Baik. Yosan tidak bisa dipakai tanpa persetujuan ini, tetapi data Anda tetap "
    "tersimpan. Kirim /start untuk membacanya lagi, atau /delete untuk menghapus data Anda.",
    "en": "Okay. Yosan can't be used without this agreement, but your data stays as it is. "
    "Send /start to read it again, or /delete to delete your data.",
    "ja": "わかりました。この規約に同意しないと Yosan は使えませんが、あなたのデータはそのまま"
    "残ります。もう一度読むには /start を、データを削除するには /delete を送ってください。",
}
UNAVAILABLE = {
    "id": "Yosan belum siap menerima pengguna. Silakan coba lagi nanti.",
    "en": "Yosan isn't ready for new people yet. Please try again later.",
    "ja": "Yosan はまだ新しい方を受け付けていません。しばらくしてからもう一度お試しください。",
}


def terms_url(web_url: str) -> str:
    return f"{web_url.rstrip('/')}/terms"


def agreement_buttons(
    language: Language, version: int, invite_token: str | None
) -> InlineKeyboardMarkup:
    accepting = (
        AcceptTermsToJoin(answer="yes", version=version, invite_token=invite_token)
        if invite_token
        else AcceptTerms(answer="yes", version=version)
    )
    accept, decline = BUTTONS[language]
    row = [
        InlineKeyboardButton(text=accept, callback_data=accepting.pack()),
        InlineKeyboardButton(text=decline, callback_data=DeclineTerms(answer="no").pack()),
    ]
    return InlineKeyboardMarkup(inline_keyboard=[row])


def with_bold_heading(summary: str) -> Text:
    """The summary's first line in bold, so the request to accept stands out."""
    heading, newline, rest = summary.partition("\n")
    return Text(Bold(heading), newline, rest)


async def show_agreement(
    reply_to: Message,
    who: User,
    client: AvaClient,
    web_url: str,
    invite_token: str | None = None,
) -> None:
    """The summary with its buttons, or a "not ready" line while the operator is unset."""
    language = language_of(who)
    try:
        agreement = await client.agreement(language)
    except httpx.HTTPStatusError:
        await reply_to.answer(UNAVAILABLE[language])  # Yosan won't show an agreement naming nobody
        return
    version = int(agreement["version"])
    summary = SUMMARY[language].format(version=version, url=terms_url(web_url))
    await reply_to.answer(
        reply_markup=agreement_buttons(language, version, invite_token),
        link_preview_options=LinkPreviewOptions(is_disabled=True),
        **sendable(with_bold_heading(summary)),
    )
