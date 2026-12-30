"""The agreement on Telegram (D35): a summary, Accept and Decline, and a link to the full text.

Shown to anyone who hasn't accepted the newest version that needs it, before the
bot does anything else. Nothing about a newcomer is kept until they tap Accept.
The summary follows the language of the person's Telegram (bot/language.py):
Indonesian, Japanese, or English otherwise. The full text is the web app's public
`/terms` page. The Indonesian uses the formal "Anda", like the agreement itself, and
the Japanese the polite form.
"""

from dataclasses import dataclass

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
from bot.agreement_points import FINGERPRINT_POINT, UNPAID_POINT
from bot.button_data import AcceptTerms, AcceptTermsToJoin, DeclineTerms
from bot.cell import sendable
from bot.language import Language, language_of
from bot.offer_lines import telegram_offer

# Button data: "terms:yes:<version>" or "terms:yes:<version>:<invite token>", and "terms:no".
# An invite opened before accepting rides along, so accepting can still join the business.

SUMMARY = {
    "id": (
        "Sebelum mulai, mohon setujui ketentuan dan pemberitahuan privasi Yosan "
        "(versi {version}):\n"
        "• Yosan menyimpan transaksi yang Anda simpan, foto struk (terenkripsi, hanya untuk "
        "Anda), serta ID dan nama Telegram Anda.\n"
        "• Pertanyaan Anda dan transaksi yang dipakai untuk menjawabnya dikirim ke SumoPod "
        "(model AI), mungkin di luar Indonesia, begitu juga nama transaksi yang kategorinya "
        "perlu ditebak. Foto tidak, kecuali Anda menyalakan pembacaan struk.\n"
        "• Pengelola melihat nama Telegram dan @username Anda, agar tahu siapa yang memakai "
        "Yosan. Untuk memperbaiki masalah, pengelola bisa melihat pesan Anda, balasan Yosan, "
        "dan transaksi Anda di halaman admin. Foto struk dan berkas lain tidak.\n"
        + UNPAID_POINT["id"]
        + "• Anda memilih username Yosan, yang juga dilihat pengelola. Jika Anda membayar paket, "
        "Yosan menyimpan pembayaran dan bukti transfernya untuk diperiksa pengelola, dan nomor "
        "kontak Anda agar pengelola bisa menghubungi Anda jika ada masalah. Catatan pembayaran "
        "yang disetujui disimpan 10 tahun, juga setelah akun dihapus.\n"
        + FINGERPRINT_POINT["id"]
        + "• Jika Yosan salah membaca transaksi, pengelola boleh memperbaikinya (tidak pernah "
        "menghapusnya), dan Anda diberi tahu di sini.\n"
        "• Yosan bukan nasihat keuangan dan bisa keliru.\n"
        "• Jangan kirim PIN, kata sandi, OTP, atau nomor kartu. Yang Anda kirim menjadi "
        "tanggung jawab Anda.\n"
        "• Anda bisa menghapus data Anda kapan saja dengan /delete.\n"
        "• Anda minimal berusia 18 tahun, atau mendapat izin orang tua atau wali.\n\n"
        "Baca selengkapnya: {url}"
    ),
    "en": (
        "Before we start, please accept Yosan's terms and privacy notice (version {version}):\n"
        "• Yosan keeps the entries you save, receipt photos (encrypted, only for you) and "
        "your Telegram id and name.\n"
        "• Your questions and the entries used to answer them go to SumoPod (an AI model), "
        "possibly outside Indonesia, and so does an entry's name when its category needs "
        "guessing. Photos don't, unless you switch on receipt reading.\n"
        "• The operator sees your Telegram name and @username, to know who uses Yosan. To "
        "fix problems, they can see your messages, Yosan's replies and your entries on the "
        "admin page. Not your receipt photos or other files.\n"
        + UNPAID_POINT["en"]
        + "• You choose a Yosan username, which the operator sees too. If you pay for a plan, "
        "Yosan keeps the payment and its proof of transfer for the operator to check, and your "
        "contact number so they can reach you if something goes wrong. The "
        "record of an approved payment is kept for 10 years, also after the account is "
        "deleted.\n"
        + FINGERPRINT_POINT["en"]
        + "• If Yosan read an entry wrong, the operator may fix it (never delete it), and "
        "you'll be told here.\n"
        "• Yosan isn't financial advice and can be wrong.\n"
        "• Don't send PINs, passwords, OTP codes or card numbers. What you send is your "
        "responsibility.\n"
        "• You can delete your data at any time with /delete.\n"
        "• You're 18 or older, or have a parent's or guardian's consent.\n\n"
        "Read it in full: {url}"
    ),
    "ja": (
        "はじめる前に、Yosan の利用規約とプライバシーに関するお知らせ（バージョン{version}）に"
        "同意してください。\n"
        "• Yosan は、あなたが保存した記録、レシートの写真（暗号化され、あなたにだけ表示）、"
        "Telegram の ID と名前を保管します。\n"
        "• 質問と、その回答に使う記録は SumoPod（AI モデル）に送られ、インドネシア国外で"
        "処理されることがあります。カテゴリを推測する必要がある記録の名前も送られます。"
        "写真は、レシートの読み取りをオンにしない限り送られません。\n"
        "• 誰が使っているかを知るため、運営者にはあなたの Telegram の名前と @ユーザー名が"
        "表示されます。問題を直すため、運営者は管理画面であなたのメッセージ、Yosan の返信、"
        "記録を見ることがあります。レシートの写真とほかのファイルは含まれません。\n"
        + UNPAID_POINT["ja"]
        + "• Yosan のユーザー名を選びます。運営者にも表示されます。プランの料金を支払うと、"
        "Yosan はお支払いと振込の控えを保管し、運営者が確認します。問題があるときに運営者が"
        "連絡できるよう、連絡先の電話番号も保管します。承認されたお支払いの記録は、"
        "アカウントを削除したあとも含めて10年間保管します。\n"
        + FINGERPRINT_POINT["ja"]
        + "• Yosan が記録を読み間違えたとき、運営者が修正することがあります（削除はしません）。"
        "修正はここでお知らせします。\n"
        "• Yosan は金融に関する助言ではなく、誤ることもあります。\n"
        "• PIN、パスワード、OTP、カード番号は送らないでください。送ったものはあなたの責任です。\n"
        "• /delete でいつでもデータを削除できます。\n"
        "• 18歳以上であるか、親または保護者の同意を得ている必要があります。\n"
        "• 正本はインドネシア語版です。\n\n"
        "全文はこちら：{url}"
    ),
}
# Someone already in Yosan who owes a newer version: what to say instead of "Before we
# start", and what that version changed, so they don't have to hunt through the text.
RENEWED = {
    "id": "Ketentuan Yosan berubah (versi {version}). Mohon setujui lagi untuk lanjut:",
    "en": "Yosan's terms have changed (version {version}). Please accept them to continue:",
    "ja": "Yosan の規約が変わりました（バージョン{version}）。"
    "続けるには、もう一度同意してください。",
}
CHANGES: dict[int, dict[Language, str]] = {
    11: {
        "id": "Baru: Yosan kini layanan berbayar, dengan bulan pertama gratis. Jika akun Anda "
        "sudah ada sebelum versi 11 berlaku, Anda tetap bisa memakai Yosan tanpa membayar. "
        "Yosan kini menyimpan username yang Anda pilih dan, jika Anda membayar paket, "
        "pembayaran, bukti transfernya, dan nomor kontak Anda. Email Anda, jika "
        "ada, juga dipakai untuk kabar pembayaran dan pengingat paket.",
        "en": "New: Yosan is now a paid service, with the first month free. If your account "
        "existed before version 11 took effect, you can keep using Yosan without paying. Yosan now "
        "keeps the username you choose and, if you pay for a plan, the payment, its proof "
        "of transfer and your contact number. Your email, if you have one, is also "
        "used for payment news and plan reminders.",
        "ja": "新しい点：Yosan は有料のサービスになり、最初の1か月は無料です。"
        "バージョン11が有効になる前からアカウントがある場合は、支払わずに使い続けられます。"
        "あなたが選ぶユーザー名と、プランの料金を支払った場合はお支払い、振込の控え、"
        "連絡先の電話番号を保管します。"
        "メールアドレスがある場合は、お支払いとプランのお知らせにも使います。",
    },
    5: {
        "id": "Baru: pengelola melihat nama Telegram dan @username Anda. Ke depan, Yosan "
        "hanya meminta persetujuan lagi untuk perubahan besar; fitur baru yang memakai data "
        "dengan cara baru mati sampai Anda menyalakannya.",
        "en": "New: the operator sees your Telegram name and @username. From now on, Yosan "
        "asks again only for big changes; a new feature that uses data in a new way stays "
        "off until you switch it on.",
        "ja": "新しい点：運営者にあなたの Telegram の名前と @ユーザー名が表示されます。今後、"
        "もう一度同意をお願いするのは大きな変更のときだけです。データを新しい方法で使う"
        "新機能は、オンにするまでオフのままです。",
    },
    4: {
        "id": "Baru: jika Yosan salah membaca transaksi, pengelola boleh memperbaikinya, dan "
        "Anda diberi tahu di sini.",
        "en": "New: if Yosan read an entry wrong, the operator may fix it, and you'll be told "
        "here.",
        "ja": "新しい点：Yosan が記録を読み間違えたとき、運営者が修正することがあり、"
        "そのことをここでお知らせします。",
    },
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


@dataclass(frozen=True)
class AgreementPrompt:
    """Why the agreement is shown: an invite opened before accepting rides along, and
    someone already in Yosan who owes a newer version is told what changed."""

    invite_token: str | None = None
    is_renewal: bool = False
    is_offer_told: bool = False  # a newcomer hears what Yosan costs first (D160)


def summary_text(language: Language, version: int, url: str, is_renewal: bool) -> str:
    """The summary to accept; someone already in Yosan sees what changed first."""
    summary = SUMMARY[language].format(version=version, url=url)
    if not is_renewal:
        return summary
    _first_heading, _newline, points = summary.partition("\n")
    heading = RENEWED[language].format(version=version)
    change = newest_change(version, language)
    return f"{heading}\n{change}\n\n{points}" if change else f"{heading}\n{points}"


def newest_change(version: int, language: Language) -> str | None:
    """The note of the newest version up to `version` that has one. A correction (D49, as
    v6) has none, so someone who still owes the version before it reads that one's note."""
    for number in range(version, 0, -1):
        if number in CHANGES:
            return CHANGES[number].get(language)
    return None


def with_bold_heading(summary: str) -> Text:
    """The summary's first line in bold, so the request to accept stands out."""
    heading, newline, rest = summary.partition("\n")
    return Text(Bold(heading), newline, rest)


def _shown(summary: str, language: Language, web_url: str, prompt: AgreementPrompt) -> Text:
    """The summary; for a newcomer once plans have a start day, under what Yosan costs."""
    if prompt.is_renewal or not prompt.is_offer_told:
        return with_bold_heading(summary)
    return Text(telegram_offer(language, web_url), "\n\n", with_bold_heading(summary))


async def show_agreement(
    reply_to: Message,
    who: User,
    client: AvaClient,
    web_url: str,
    prompt: AgreementPrompt | None = None,
) -> None:
    """The summary with its buttons, or a "not ready" line while the operator is unset."""
    prompt = prompt or AgreementPrompt()
    language = language_of(who)
    try:
        agreement = await client.agreement(language)
    except httpx.HTTPStatusError:
        await reply_to.answer(UNAVAILABLE[language])  # Yosan won't show an agreement naming nobody
        return
    version = int(agreement["version"])
    summary = summary_text(language, version, terms_url(web_url), prompt.is_renewal)
    await reply_to.answer(
        reply_markup=agreement_buttons(language, version, prompt.invite_token),
        link_preview_options=LinkPreviewOptions(is_disabled=True),
        **sendable(_shown(summary, language, web_url, prompt)),
    )
