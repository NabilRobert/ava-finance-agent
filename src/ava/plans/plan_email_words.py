"""What a plan's emails say (D138), in Indonesian, English and Japanese.

The reminders say what the chats' do (bot/ending_lines.py; test_plan_email_words.py keeps
them the same), and one more says the payment was approved. Each is a headline and one step,
with a link to the Paket page, drawn in the welcome email's frame (signin/email_html.py:
welcome_email_html), so every email of Yosan looks the same. Never a code or bank details.
"Approved" names no day: the code or Aktifkan can move the plan's days, and the email must
stay true (the Paket page shows them).
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final

from ava.agreement import Language
from ava.ask.plain_periods import Period
from ava.ask.plain_replies import period_text
from ava.content.sheet_tables import DEFAULT_THEME
from ava.plans.unpaid import GRACE_DAYS
from ava.signin.email_sender import PlanEmail, PlanEmailDays, PlanEmailKind
from ava.signin.email_words import CODE_EMAILS, SIGN_OFF, about_url, plain
from ava.signin.welcome_email import WelcomeEmailParts

PLAN_PAGE_PATH: Final = "/plan"  # the web's Paket page (web/src/lib/pages.ts)


@dataclass(frozen=True)
class PlanEmailWords:
    subject: str  # also the headline; before_deletion's has {deleted_on}
    highlight: str  # the phrase of the headline shown on a highlight
    step: str  # {ends_on}, {grace_end}, {frozen_on}, {deleted_on}, {grace_days}; **bold**


PLAN_EMAILS: Final[dict[Language, dict[PlanEmailKind, PlanEmailWords]]] = {
    "id": {
        "ends_soon": PlanEmailWords(
            "Masa pakai Yosan-mu segera berakhir",
            "segera berakhir",
            "Masa pakai Yosan-mu berakhir **{ends_on}**. Kalau tidak diperpanjang, akunmu "
            "dibekukan mulai **{frozen_on}**, lalu akun dan semua datanya dihapus "
            "**{deleted_on}**.",
        ),
        "last_day": PlanEmailWords(
            "Hari ini hari terakhir masa pakai Yosan-mu",
            "hari terakhir",
            "Hari ini hari terakhir masa pakai Yosan-mu, lalu ada {grace_days} hari tambahan. "
            "Kalau tidak diperpanjang, akunmu dibekukan mulai **{frozen_on}**, lalu akun dan "
            "semua datanya dihapus **{deleted_on}**.",
        ),
        "extra_day": PlanEmailWords(
            "Kamu sedang memakai hari tambahan",
            "hari tambahan",
            "Kamu sedang memakai hari tambahan, sampai **{grace_end}**. Kalau tidak "
            "diperpanjang, akunmu dibekukan mulai **{frozen_on}**, lalu akun dan semua datanya "
            "dihapus **{deleted_on}**.",
        ),
        "last_extra_day": PlanEmailWords(
            "Hari ini hari tambahan terakhirmu",
            "hari tambahan terakhirmu",
            "Hari ini hari tambahan terakhirmu. Kalau tidak diperpanjang, mulai **{frozen_on}** "
            "akunmu dibekukan: Yosan tidak mencatat atau menjawab. Akun dan semua datanya "
            "dihapus **{deleted_on}**.",
        ),
        "before_deletion": PlanEmailWords(
            "Akun Yosan-mu akan dihapus {deleted_on}",
            "akan dihapus",
            "Akunmu dibekukan karena masa pakainya habis. Akun dan semua datanya akan dihapus "
            "**{deleted_on}** dan tidak bisa dikembalikan. Bayar sebelum **{deleted_on}** untuk "
            "membukanya lagi. Untuk menyimpan salinannya, buka Akun di web, lalu Ekspor data.",
        ),
        "plan_started": PlanEmailWords(
            "Paket Pribadimu sudah aktif",
            "sudah aktif",
            "Paket Pribadimu aktif sampai **{ends_on}**. Terima kasih!",
        ),
        "active_again": PlanEmailWords(
            "Akunmu aktif lagi",
            "aktif lagi",
            "Akunmu sudah aktif lagi sekarang: kamu bisa mencatat dan bertanya lagi. "
            "Paketmu berjalan dari **{first_day}** sampai **{ends_on}**.",
        ),
        "approved": PlanEmailWords(
            "Pembayaranmu disetujui",
            "disetujui",
            "Terima kasih! Buka halaman Paket untuk melihat kapan Pribadi-mu berjalan.",
        ),
    },
    "en": {
        "ends_soon": PlanEmailWords(
            "Your time with Yosan ends soon",
            "ends soon",
            "Your time with Yosan ends on **{ends_on}**. If it isn't renewed, your account is "
            "frozen from **{frozen_on}**, then the account and all its data are deleted on "
            "**{deleted_on}**.",
        ),
        "last_day": PlanEmailWords(
            "Today is the last day of your time with Yosan",
            "last day",
            "Today is the last day of your time with Yosan, then there are {grace_days} extra "
            "days. If it isn't renewed, your account is frozen from **{frozen_on}**, then the "
            "account and all its data are deleted on **{deleted_on}**.",
        ),
        "extra_day": PlanEmailWords(
            "You're using your extra days",
            "extra days",
            "You're using your extra days, until **{grace_end}**. If it isn't renewed, your "
            "account is frozen from **{frozen_on}**, then the account and all its data are "
            "deleted on **{deleted_on}**.",
        ),
        "last_extra_day": PlanEmailWords(
            "Today is your last extra day",
            "last extra day",
            "Today is your last extra day. If it isn't renewed, your account is frozen from "
            "**{frozen_on}**: Yosan won't record or answer. The account and all its data are "
            "deleted on **{deleted_on}**.",
        ),
        "before_deletion": PlanEmailWords(
            "Your Yosan account will be deleted on {deleted_on}",
            "will be deleted",
            "Your account is frozen because its time ended. The account and all its data will be "
            "deleted on **{deleted_on}** and can't be brought back. Pay before **{deleted_on}** to "
            "open it again. To keep a copy, open Account on the web, then Export data.",
        ),
        "plan_started": PlanEmailWords(
            "Your Pribadi plan is active",
            "is active",
            "Your Pribadi plan is active until **{ends_on}**. Thank you!",
        ),
        "active_again": PlanEmailWords(
            "Your account is active again",
            "active again",
            "Your account is active again now: you can record and ask again. "
            "Your plan runs from **{first_day}** until **{ends_on}**.",
        ),
        "approved": PlanEmailWords(
            "Your payment was approved",
            "approved",
            "Thank you! Open the Plan page to see when your Pribadi runs.",
        ),
    },
    "ja": {
        "ends_soon": PlanEmailWords(
            "Yosan の利用期間はまもなく終わります",
            "まもなく終わります",
            "Yosan の利用期間は**{ends_on}**に終わります。延長しない場合、アカウントは"
            "**{frozen_on}**から凍結され、**{deleted_on}**にすべてのデータとともに削除されます。",
        ),
        "last_day": PlanEmailWords(
            "今日は Yosan の利用期間の最終日です",
            "最終日",
            "今日は Yosan の利用期間の最終日で、その後に追加の{grace_days}日があります。延長しな"
            "い場合、アカウントは**{frozen_on}**から凍結され、**{deleted_on}**にすべてのデータと"
            "ともに削除されます。",
        ),
        "extra_day": PlanEmailWords(
            "追加の日を利用中です",
            "追加の日",
            "追加の日を利用中です（**{grace_end}**まで）。延長しない場合、アカウントは"
            "**{frozen_on}**から凍結され、**{deleted_on}**にすべてのデータとともに削除されます。",
        ),
        "last_extra_day": PlanEmailWords(
            "今日は追加の日の最終日です",
            "最終日",
            "今日は追加の日の最終日です。延長しない場合、**{frozen_on}**からアカウントが凍結され"
            "、Yosan は記録も回答もしません。アカウントとすべてのデータは**{deleted_on}**に削除さ"
            "れます。",
        ),
        "before_deletion": PlanEmailWords(
            "Yosan のアカウントは{deleted_on}に削除されます",
            "削除されます",
            "利用期間が終わったため、アカウントは凍結されています。アカウントとすべてのデータは"
            "**{deleted_on}**に削除され、元に戻せません。**{deleted_on}**より前に"
            "お支払いいただくと、また使えるようになります。コピーを残すには、"
            "ウェブのアカウントを開き、データを書き出すを選んでください。",
        ),
        "plan_started": PlanEmailWords(
            "Pribadi プランが有効になりました",
            "有効になりました",
            "Pribadi プランは**{ends_on}**まで有効です。ありがとうございます！",
        ),
        "active_again": PlanEmailWords(
            "アカウントがまた使えるようになりました",
            "また使える",
            "アカウントはもうまた使えます。記録も質問もできます。"
            "プランの期間は**{first_day}**から**{ends_on}**までです。",
        ),
        "approved": PlanEmailWords(
            "お支払いが承認されました",
            "承認",
            "ありがとうございます！Pribadi の期間はプランのページで確認できます。",
        ),
    },
}
# "extra_day" for someone whose free month was used before: why they begin in the extra days.
USED_FREE_MONTH: Final[dict[Language, str]] = {
    "id": "Bulan gratis sudah pernah dipakai dengan Telegram, nomor atau email ini, jadi kamu "
    "punya waktu sampai **{grace_end}** untuk membayar. Kalau tidak dibayar, akunmu dibekukan "
    "mulai **{frozen_on}**, lalu akun dan semua datanya dihapus **{deleted_on}**.",
    "en": "The free month was already used with this Telegram, number or email, so you have until "
    "**{grace_end}** to pay. If it isn't paid, your account is frozen from **{frozen_on}**, then "
    "the account and all its data are deleted on **{deleted_on}**.",
    "ja": "この Telegram、電話番号またはメールアドレスでは無料の一か月がすでに使われているため、"
    "お支払いの期限は**{grace_end}**です。お支払いがない場合、アカウントは**{frozen_on}**から凍結され、"
    "**{deleted_on}**にすべてのデータとともに削除されます。",
}
# One line on why the email came (D138): the account's address and the agreement's consent.
WHY_THIS_EMAIL: Final[dict[Language, str]] = {
    "id": "Kamu menerima email ini karena akun Yosan-mu memakai alamat ini dan kamu "
    "menyetujui email tentang paketmu.",
    "en": "You get this email because your Yosan account uses this address and you agreed "
    "to emails about your plan.",
    "ja": "Yosan のアカウントにこのアドレスが登録され、プランに関するメールに同意いただいたため、"
    "このメールをお送りしています。",
}
OPEN_PLAN_PAGE: Final[dict[Language, str]] = {
    "id": "Buka halaman Paket",
    "en": "Open the Plan page",
    "ja": "プランのページを開く",
}


def plan_email_parts(email: PlanEmail, web_url: str) -> WelcomeEmailParts:
    """The subject, the plain text and the pieces of the HTML for `email`, in its language."""
    words = PLAN_EMAILS[email.language][email.kind]
    footer = CODE_EMAILS[email.language]  # one footer for every email
    said_days = _said_days(email.days, email.language)
    subject = words.subject.format(**said_days)
    is_used = email.is_free_month_used and email.kind == "extra_day"
    step = (USED_FREE_MONTH[email.language] if is_used else words.step).format(**said_days)
    page_url = f"{web_url.rstrip('/')}{PLAN_PAGE_PATH}"
    open_link = OPEN_PLAN_PAGE[email.language]
    about_page = about_url(web_url)
    never_asks = footer.never_asks
    about = f"{WHY_THIS_EMAIL[email.language]} {footer.about}"
    text = "\n\n".join(
        [
            subject,
            plain(step),
            f"{open_link}: {page_url}",
            SIGN_OFF,
            "--",
            f"{about} {footer.about_link} {about_page}\n{never_asks}",
        ]
    )
    return WelcomeEmailParts(
        language=email.language,
        theme=DEFAULT_THEME,  # Ava keeps no theme per person; the web's default
        subject=subject,
        headline=subject,
        highlight=words.highlight,
        step=step,
        open_link=open_link,
        web_url=page_url,
        about=about,
        about_link=footer.about_link,
        about_url=about_page,
        never_asks=never_asks,
        text=text,
    )


def _said_days(days: PlanEmailDays | None, language: Language) -> dict[str, str]:
    """What the words' {names} stand for; none for an email that names no day."""
    if days is None:
        return {}
    last_extra_day = days.frozen_on - timedelta(days=1)
    first_day = days.first_day or days.ends_on  # only a plan start's words name it
    return {
        "first_day": _written(first_day, language),
        "ends_on": _written(days.ends_on, language),
        "grace_end": _written(last_extra_day, language),
        "frozen_on": _written(days.frozen_on, language),
        "deleted_on": "" if days.deleted_on is None else _written(days.deleted_on, language),
        "grace_days": str(GRACE_DAYS),
    }


def _written(day: date, language: Language) -> str:
    return period_text(Period(day, day), language)
