"""What a plan's emails say (D138), in Indonesian, English and Japanese.

Four kinds: the three reminders (the end in 3 days, the last day, now on Gratis) and the
payment approved. Each is a headline and one step, with a link to the Paket page, drawn in
the welcome email's frame (signin/email_html.py: welcome_email_html), so every email of
Yosan looks the same. Never a code or bank details. "Approved" names no day: the code or
Aktifkan can move the plan's days, and the email must stay true (the Paket page shows them).
"""

from dataclasses import dataclass
from datetime import date
from typing import Final

from ava.agreement import Language
from ava.ask.plain_periods import Period
from ava.ask.plain_replies import period_text
from ava.content.sheet_tables import DEFAULT_THEME
from ava.plans.former_gratis import FORMER_GRATIS_QUESTIONS_A_DAY, FORMER_GRATIS_RECEIPTS_A_MONTH
from ava.signin.email_sender import PlanEmail, PlanEmailKind
from ava.signin.email_words import CODE_EMAILS, SIGN_OFF, about_url, plain
from ava.signin.welcome_email import WelcomeEmailParts

PLAN_PAGE_PATH: Final = "/plan"  # the web's Paket page (web/src/lib/pages.ts)


@dataclass(frozen=True)
class PlanEmailWords:
    subject: str  # also the headline
    highlight: str  # the phrase of the headline shown on a highlight
    step: str  # {day}, {questions}, {receipts} where its kind has them; **bold**


PLAN_EMAILS: Final[dict[Language, dict[PlanEmailKind, PlanEmailWords]]] = {
    "id": {
        "ends_soon": PlanEmailWords(
            "Paket Pribadimu segera berakhir",
            "segera berakhir",
            "Paket Pribadimu berakhir **{day}**. Untuk memperpanjang, buka halaman Paket. "
            "Hari yang sudah dibayar tidak hilang.",
        ),
        "last_day": PlanEmailWords(
            "Hari ini hari terakhir paket Pribadimu",
            "hari terakhir",
            "Mulai **{day}** paketmu jadi Gratis. Untuk memperpanjang, buka halaman Paket.",
        ),
        "on_gratis": PlanEmailWords(
            "Paketmu sekarang Gratis",
            "Gratis",
            "Kamu bisa bertanya **{questions} pertanyaan AI sehari** dan mengirim "
            "**{receipts} foto struk sebulan**. Mau Pribadi lagi? Buka halaman Paket.",
        ),
        "approved": PlanEmailWords(
            "Pembayaranmu disetujui",
            "disetujui",
            "Terima kasih! Buka halaman Paket untuk melihat kapan Pribadi-mu berjalan.",
        ),
    },
    "en": {
        "ends_soon": PlanEmailWords(
            "Your Pribadi plan ends soon",
            "ends soon",
            "Your Pribadi plan ends on **{day}**. To renew, open the Plan page. Days you've "
            "paid for aren't lost.",
        ),
        "last_day": PlanEmailWords(
            "Today is the last day of your Pribadi plan",
            "last day",
            "From **{day}** you'll be on Gratis. To renew, open the Plan page.",
        ),
        "on_gratis": PlanEmailWords(
            "You're on Gratis now",
            "Gratis",
            "You can ask **{questions} AI questions a day** and send **{receipts} receipt "
            "photos a month**. Want Pribadi again? Open the Plan page.",
        ),
        "approved": PlanEmailWords(
            "Your payment was approved",
            "approved",
            "Thank you! Open the Plan page to see when your Pribadi runs.",
        ),
    },
    "ja": {
        "ends_soon": PlanEmailWords(
            "Pribadi プランはまもなく終了します",
            "まもなく終了",
            "Pribadi プランは **{day}** に終了します。"
            "延長するには、プランのページを開いてください。"
            "お支払い済みの日数はなくなりません。",
        ),
        "last_day": PlanEmailWords(
            "今日は Pribadi プランの最終日です",
            "最終日",
            "**{day}** から Gratis になります。延長するには、プランのページを開いてください。",
        ),
        "on_gratis": PlanEmailWords(
            "Gratis プランになりました",
            "Gratis",
            "AIへの質問は **1日 {questions} 回**、レシート写真は **1か月 {receipts} 枚** です。"
            "Pribadi に戻すには、プランのページを開いてください。",
        ),
        "approved": PlanEmailWords(
            "お支払いが承認されました",
            "承認",
            "ありがとうございます！Pribadi の期間はプランのページで確認できます。",
        ),
    },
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
    step = _step(words, email)
    page_url = f"{web_url.rstrip('/')}{PLAN_PAGE_PATH}"
    open_link = OPEN_PLAN_PAGE[email.language]
    about_page = about_url(web_url)
    never_asks = footer.never_asks
    about = f"{WHY_THIS_EMAIL[email.language]} {footer.about}"
    text = "\n\n".join(
        [
            words.subject,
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
        subject=words.subject,
        headline=words.subject,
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


def _step(words: PlanEmailWords, email: PlanEmail) -> str:
    day = "" if email.day is None else _written(email.day, email.language)
    return words.step.format(
        day=day,
        questions=FORMER_GRATIS_QUESTIONS_A_DAY,  # stopgap until the Gratis words go (D160)
        receipts=FORMER_GRATIS_RECEIPTS_A_MONTH,
    )


def _written(day: date, language: Language) -> str:
    return period_text(Period(day, day), language)
