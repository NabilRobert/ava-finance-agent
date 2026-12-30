"""What Telegram says about paying for a plan (D140), in Indonesian, English and Japanese.

Telegram allows no payment for a digital service there but its own Stars. So no line here
holds a price, an amount, a code or a bank detail: each one points to the web's Paket page.
The admin's reason for a rejection is on that page too, as it may name an amount. The rest of
what the bot says about a plan is shared with WhatsApp (bot/plan_lines.py).

`{web}` is the command that brings the sign-in link. `{day}` is a date written out.
"""

from dataclasses import dataclass
from typing import Final

from bot.frozen_lines import still_frozen
from bot.language import Language
from bot.plan_lines import written_day

WEB_COMMAND: Final = "/web"


@dataclass(frozen=True)
class TelegramPlanLines:
    # The one answer to a code, or to "sudah transfer" in words or under a photo
    pay_on_the_web: str  # {web}
    or_on_whatsapp: str  # only for an account with a WhatsApp connected
    meant_spending: str  # after a code: a parcel's price can look like one
    # "paket", and what the admin's decision is told with
    to_pay: str  # {months} {web}
    rejected: str  # {web}
    approved: str  # {web}
    runs_by_itself: str  # {day} {last_day}
    undone: str  # {web}


TELEGRAM_PLAN_LINES: Final[dict[Language, TelegramPlanLines]] = {
    "id": TelegramPlanLines(
        pay_on_the_web="Pembayaran paket tidak bisa lewat Telegram. Bayar, kirim buktinya, dan "
        "aktifkan paketmu di halaman Paket di web: kirim “{web}” untuk tautannya.",
        or_on_whatsapp="Bukti dan kodenya juga bisa dikirim di chat WhatsApp yang terhubung ke "
        "akun ini.",
        meant_spending="Kalau maksudmu pengeluaran, tulis “beli paket” lalu harganya.",
        to_pay="Permintaan Pribadimu ({months} bulan) menunggu pembayaran. Bayar dan kirim "
        "buktinya di halaman Paket di web: kirim “{web}” untuk tautannya.",
        rejected="Bukti pembayaranmu belum bisa diterima. Lihat alasannya dan kirim bukti yang "
        "baru di halaman Paket di web: kirim “{web}” untuk tautannya.",
        approved="Pembayaranmu sudah disetujui. Buka halaman Paket di web dan tekan Aktifkan "
        "sekarang. Kirim “{web}” untuk tautannya.",
        runs_by_itself="Tanpa menekannya pun, paketmu berjalan sendiri mulai {day} sampai "
        "{last_day}.",
        undone="Persetujuan pembayaranmu dibatalkan, dan hari paket dari pembayaran itu diambil "
        "kembali. Buka halaman Paket di web: kirim “{web}” untuk tautannya. Kalau ini "
        "mengejutkanmu, kirim /lapor untuk menulis ke kami.",
    ),
    "en": TelegramPlanLines(
        pay_on_the_web="A plan can't be paid for on Telegram. Pay, send the proof and switch "
        "your plan on at the web's Plan page: send “{web}” for the link.",
        or_on_whatsapp="You can also send the proof and the code in the WhatsApp chat connected "
        "to this account.",
        meant_spending="If you meant a spending, write “beli paket” and its price.",
        to_pay="Your Pribadi request (months: {months}) is waiting for payment. Pay and send "
        "the proof on the web's Plan page: send “{web}” for the link.",
        rejected="Your proof of payment couldn't be accepted. See why, and send a new one, on "
        "the web's Plan page: send “{web}” for the link.",
        approved="Your payment is approved. Open the web's Plan page and press Start now. "
        "Send “{web}” for the link.",
        runs_by_itself="Even if you don't press it, your plan runs by itself from {day} to "
        "{last_day}.",
        undone="The approval of your payment was cancelled, and the plan days from that payment "
        "were taken back. Open the web's Plan page: send “{web}” for the link. If that's a "
        "surprise, send /lapor to write to us.",
    ),
    "ja": TelegramPlanLines(
        pay_on_the_web="Telegram ではプランのお支払いはできません。お支払い、証明の送信、"
        "プランの有効化は、ウェブのプランのページでお願いします。"
        "「{web}」と送るとリンクが届きます。",
        or_on_whatsapp="このアカウントに接続した WhatsApp のチャットでも、証明とコードを送れます。",
        meant_spending="支出のつもりなら「beli paket」のあとに金額を書いてください。",
        to_pay="Pribadi のお申し込み（{months}か月）はお支払い待ちです。"
        "お支払いと証明の送信は、ウェブのプランのページでお願いします。"
        "「{web}」と送るとリンクが届きます。",
        rejected="お支払いの証明を受け付けられませんでした。理由の確認と新しい証明の送信は、"
        "ウェブのプランのページでお願いします。「{web}」と送るとリンクが届きます。",
        approved="お支払いが承認されました。ウェブのプランのページを開いて、"
        "「今すぐ始める」を押してください。「{web}」と送るとリンクが届きます。",
        runs_by_itself="押さなくても、{day} から {last_day} まで自動で使えます。",
        undone="お支払いの承認が取り消され、そのお支払いの分のプランの日数がなくなりました。"
        "ウェブのプランのページで確認できます。「{web}」と送るとリンクが届きます。"
        "お心当たりがない場合は /lapor と送ってお知らせください。",
    ),
}


def pay_elsewhere_text(language: Language, *, has_whatsapp: bool) -> str:
    """The one answer to anything about a payment that is sent to the bot."""
    lines = TELEGRAM_PLAN_LINES[language]
    on_the_web = lines.pay_on_the_web.format(web=WEB_COMMAND)
    return f"{on_the_web}\n{lines.or_on_whatsapp}" if has_whatsapp else on_the_web


def approved_text(language: Language, starts_by: str | None, active_until: str | None) -> str:
    """The approval, with the days the plan runs if the button is never pressed. An approved
    request always has both ISO days; a None leaves that line out."""
    lines = TELEGRAM_PLAN_LINES[language]
    approved = lines.approved.format(web=WEB_COMMAND)
    if starts_by is None or active_until is None:
        return approved
    first, last = written_day(starts_by, language), written_day(active_until, language)
    return f"{approved}\n\n{lines.runs_by_itself.format(day=first, last_day=last)}"


def rejected_text(language: Language, deleted_on: str | None = None) -> str:
    """`deleted_on`: the ISO date a frozen account is deleted; None: it isn't frozen."""
    rejected = TELEGRAM_PLAN_LINES[language].rejected.format(web=WEB_COMMAND)
    return "\n\n".join([rejected, *still_frozen(language, "telegram", deleted_on)])


def undone_text(language: Language, deleted_on: str | None = None) -> str:
    """`deleted_on`: as in `rejected_text`."""
    undone = TELEGRAM_PLAN_LINES[language].undone.format(web=WEB_COMMAND)
    return "\n\n".join([undone, *still_frozen(language, "telegram", deleted_on)])
