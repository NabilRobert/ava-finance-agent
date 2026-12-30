"""What both chats say when a plan is ending (D138), in Indonesian, English and Japanese.

Telegram sends it at once (bot/ending_reminders.py); WhatsApp with the next reply. Each
reminder is one sentence of its own, then the plan lines' own way on: renewing before the
end, signing up again once on Gratis. Never the bank details: they are on the Paket page.
`{web}` is the word that brings the sign-in link, as in bot/plan_lines.py.
"""

from dataclasses import dataclass
from typing import Final

from ava.plans.former_gratis import FORMER_GRATIS_QUESTIONS_A_DAY, FORMER_GRATIS_RECEIPTS_A_MONTH
from ava_client.plan_reminders import PlanReminderJson
from bot.language import Language
from bot.plan_chat import SignUpHere
from bot.plan_lines import PLAN_LINES, written_day


@dataclass(frozen=True)
class EndingLines:
    ends_soon: str  # {day}: the plan's last day
    last_day: str  # {day}: the first day on Gratis
    on_gratis: str  # {questions} a day, {receipts} a month
    between: str  # what goes between two sentences: a space, or none in Japanese


ENDING_LINES: Final[dict[Language, EndingLines]] = {
    "id": EndingLines(
        ends_soon="Paket Pribadimu berakhir {day}.",
        last_day="Hari ini hari terakhir paket Pribadimu. Mulai {day} paketmu jadi Gratis.",
        on_gratis="Paketmu sekarang Gratis: {questions} pertanyaan AI sehari dan {receipts} "
        "foto struk sebulan.",
        between=" ",
    ),
    "en": EndingLines(
        ends_soon="Your Pribadi plan ends on {day}.",
        last_day="Today is the last day of your Pribadi plan. From {day} you'll be on Gratis.",
        on_gratis="You're on Gratis now: {questions} AI questions a day and {receipts} "
        "receipt photos a month.",
        between=" ",
    ),
    "ja": EndingLines(
        ends_soon="Pribadi プランは {day} に終了します。",
        last_day="今日は Pribadi プランの最終日です。{day} から Gratis になります。",
        on_gratis="Gratis プランになりました：AIへの質問は1日 {questions} 回、"
        "レシート写真は1か月 {receipts} 枚です。",
        between="",
    ),
}


def kept_language(language: str | None) -> Language:
    """The person's kept language as one the chats speak; English when it is none of them."""
    if language == "id" or language == "ja":
        return language
    return "en"


def ending_text(
    reminder: PlanReminderJson, language: Language, web: str, here: SignUpHere | None = None
) -> str:
    """One reminder in a message: what is happening, then what to do: in the chat itself
    (`here`, WhatsApp's), or on the web when that is None. Days are ISO dates."""
    lines, plan_lines = ENDING_LINES[language], here or PLAN_LINES[language]
    kind = reminder["kind"]
    if kind == "ends_soon":
        said = lines.ends_soon.format(day=written_day(reminder["ends_on"], language))
    elif kind == "last_day":
        said = lines.last_day.format(day=written_day(reminder["gratis_on"], language))
    else:
        said = lines.on_gratis.format(  # stopgap until the Gratis words go (D160)
            questions=FORMER_GRATIS_QUESTIONS_A_DAY, receipts=FORMER_GRATIS_RECEIPTS_A_MONTH
        )
    next_step = plan_lines.to_sign_up if kind == "on_gratis" else plan_lines.to_renew
    return f"{said}{lines.between}{next_step.format(web=web)}"
