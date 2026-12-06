"""The agreement on Telegram (D35): a summary, Accept and Decline, and a link to the full text.

Shown to anyone who hasn't accepted the newest version that needs it, before the
bot does anything else. Nothing about a newcomer is kept until they tap Accept.
The summary follows the language of the person's Telegram: Indonesian if it is
set to Indonesian, English otherwise. The full text is the web app's public
`/terms` page. The Indonesian uses the formal "Anda", like the agreement itself.
"""

from typing import Literal

import httpx
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
    User,
)

from ava_client import AvaClient

Language = Literal["id", "en"]
# Button data: "terms:yes:<version>" or "terms:yes:<version>:<invite token>", and "terms:no".
# An invite opened before accepting rides along, so accepting can still join the business.
ACCEPT_PREFIX = "terms:yes:"
DECLINE = "terms:no"

SUMMARY = {
    "id": (
        "Sebelum mulai, mohon setujui ketentuan dan pemberitahuan privasi Yosan "
        "(versi {version}):\n"
        "• Yosan menyimpan transaksi yang Anda simpan, foto struk (terenkripsi, hanya untuk "
        "Anda), serta ID dan nama Telegram Anda.\n"
        "• Pertanyaan Anda dan transaksi yang dipakai untuk menjawabnya dikirim ke SumoPod "
        "(model AI), mungkin di luar Indonesia. Foto tidak pernah.\n"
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
        "• Yosan isn't financial advice and can be wrong.\n"
        "• Don't send PINs, passwords, OTP codes or card numbers. What you send is your "
        "responsibility.\n"
        "• You can delete everything at any time with /delete.\n"
        "• You're 18 or older, or have a parent's or guardian's consent.\n\n"
        "Read it in full: {url}"
    ),
}
BUTTONS = {"id": ("✅ Setuju", "Tidak setuju"), "en": ("✅ I agree", "I don't agree")}
ACCEPTED = {"id": "✅ Anda menyetujui versi {version}.", "en": "✅ You accepted version {version}."}
DECLINED_NEWCOMER = {
    "id": "Baik, tidak ada yang disimpan. Yosan tidak bisa dipakai tanpa persetujuan ini. "
    "Kirim /start jika Anda berubah pikiran.",
    "en": "Okay, nothing was kept. Yosan can't be used without this agreement. "
    "Send /start if you change your mind.",
}
DECLINED_USER = {
    "id": "Baik. Yosan tidak bisa dipakai tanpa persetujuan ini, tetapi data Anda tetap "
    "tersimpan. Kirim /start untuk membacanya lagi, atau /delete untuk menghapus data Anda.",
    "en": "Okay. Yosan can't be used without this agreement, but your data stays as it is. "
    "Send /start to read it again, or /delete to delete your data.",
}
UNAVAILABLE = {
    "id": "Yosan belum siap menerima pengguna. Silakan coba lagi nanti.",
    "en": "Yosan isn't ready for new people yet. Please try again later.",
}


def language_of(who: User) -> Language:
    """Telegram sends the app's language with every update, so nothing is stored for it."""
    return "id" if (who.language_code or "").lower().startswith("id") else "en"


def terms_url(web_url: str) -> str:
    return f"{web_url.rstrip('/')}/terms"


def agreement_buttons(
    language: Language, version: int, invite_token: str | None
) -> InlineKeyboardMarkup:
    accept_data = f"{ACCEPT_PREFIX}{version}"
    if invite_token:
        accept_data += f":{invite_token}"
    accept, decline = BUTTONS[language]
    row = [
        InlineKeyboardButton(text=accept, callback_data=accept_data),
        InlineKeyboardButton(text=decline, callback_data=DECLINE),
    ]
    return InlineKeyboardMarkup(inline_keyboard=[row])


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
    await reply_to.answer(
        SUMMARY[language].format(version=version, url=terms_url(web_url)),
        reply_markup=agreement_buttons(language, version, invite_token),
        parse_mode=None,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )
