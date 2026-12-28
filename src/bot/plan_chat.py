"""What a message about a plan is answered with, for both chats (D129, D132 to D134).

Telegram (plan_messages.py) and WhatsApp (whatsapp/plan_messages.py) only bring the message
and send the lines. Everything here answers None when the message isn't about a plan after
all, or while plans are off, and the caller then treats it as on any other day.

1. A code ("PAKET 48213") is tried before anything else reads the message, so it can't
   become an entry or the answer to an older question.
2. "paket" and "sudah transfer" are read last, only where the message would have become a
   question for the model. So an amount waiting for its name can still be named "paket".
"""

from dataclasses import dataclass
from datetime import date

import httpx

from ava.ask.plain_periods import Period
from ava.ask.plain_replies import period_text
from ava.parsing.payment_words import read_payment_text
from ava.parsing.plan_words import is_plan_word, read_bare_code, read_plan_code
from ava_client import AvaClient, Upload
from ava_client.payments import (
    MyPlanRequestJson,
    PlanJson,
    PlanPayments,
    PlanRequestJson,
    Refused,
)
from ava_client.whatsapp_notices import PlanNoticeJson
from bot.language import Language
from bot.plan_lines import PLAN_LINES, PlanLines, code_message, rejected_text
from bot.replies import LINES, money

NOT_FOUND = 404
TOO_LARGE = 413
UNSUPPORTED = 415
OPEN_STATES = frozenset({"waiting_payment", "proof_sent", "rejected", "approved"})


@dataclass(frozen=True)
class PlanChat:
    """One person's chat about their plan."""

    client: AvaClient
    user_id: str
    language: Language
    web_word: str  # what brings the web's sign-in link in this chat

    @property
    def lines(self) -> PlanLines:
        return PLAN_LINES[self.language]

    @property
    def payments(self) -> PlanPayments:
        return PlanPayments(self.client)

    def day(self, iso_day: str | None) -> str:
        return written_day(iso_day, self.language)


def written_day(iso_day: str | None, language: Language) -> str:
    """ "9 April 2027"; "" when Ava names no day, which a dated line never gets."""
    if iso_day is None:
        return ""
    day = date.fromisoformat(iso_day)
    return period_text(Period(day, day), language)


async def reply_to_code(chat: PlanChat, text: str) -> list[str] | None:
    """The answer to a code; None when the message holds none, or plans are off."""
    code = read_plan_code(text) or await _own_bare_code(chat, text)
    if code is None:
        return None
    try:
        done = await chat.payments.activate(chat.user_id, code)
    except httpx.HTTPError:
        return [chat.lines.code_failed]
    if isinstance(done, Refused):
        return _code_refused(chat, done)
    line = {
        "active": chat.lines.active,
        "already_active": chat.lines.already_active,
        "wrong_code": chat.lines.wrong_code,
        "no_code": chat.lines.no_code,
    }[done["status"]]
    return [line.format(day=chat.day(done["active_until"]))]


async def _own_bare_code(chat: PlanChat, text: str) -> str | None:
    """Digits alone count only when they are the person's own waiting code; any other
    number is an amount, as always."""
    code = read_bare_code(text)
    if code is None:
        return None
    request = await open_request(chat)
    return code if request is not None and request["code"] == code else None


def _code_refused(chat: PlanChat, refused: Refused) -> list[str] | None:
    if refused.status_code == NOT_FOUND:  # plans are off
        return None
    if refused.reason == "rate_limited":
        return [chat.lines.too_many_codes.format(web=chat.web_word)]
    if refused.reason == "frozen":
        return [LINES[chat.language].frozen]
    return [chat.lines.code_failed]


async def reply_to_words(chat: PlanChat, text: str) -> list[str] | None:
    """The answer to "paket", or to "sudah transfer" while a request is open; None for
    anything else, and while plans are off."""
    if is_plan_word(text):
        return await plan_status(chat)
    if read_payment_text(text) != "only":
        return None
    request = await open_request(chat)
    if request is None:
        return None
    if request["state"] in ("waiting_payment", "rejected"):
        return [chat.lines.send_photo]
    return await plan_status(chat)


async def open_request(chat: PlanChat) -> PlanRequestJson | None:
    """The person's request that isn't finished. None: there is none, plans are off, or Ava
    couldn't be asked, and then a photo or a number is what it is on any other day."""
    try:
        mine = await chat.payments.mine(chat.user_id)
    except httpx.HTTPError:
        return None
    request = None if mine is None else mine["request"]
    return request if request is not None and request["state"] in OPEN_STATES else None


async def is_plans_on(chat: PlanChat) -> bool:
    """Whether help may name "paket"; a failed look only leaves the line out."""
    try:
        return await chat.payments.mine(chat.user_id) is not None
    except httpx.HTTPError:
        return False


async def plan_status(chat: PlanChat) -> list[str] | None:
    """The plan, its end, what is left and what to do next; None while plans are off."""
    plan = await chat.payments.plan(chat.user_id)
    mine = await chat.payments.mine(chat.user_id)
    if plan is None or mine is None:
        return None
    first = "\n".join([_plan_line(chat, plan), *_what_is_left(chat, plan)])
    request = mine["request"]
    if request is None or request["state"] not in OPEN_STATES:
        return [f"{first}\n\n{_way_to_pribadi(chat, plan, mine)}"]
    return [first, *_next_step(chat, request)]


def _plan_line(chat: PlanChat, plan: PlanJson) -> str:
    line = {
        "paid": chat.lines.on_paid,
        "free_month": chat.lines.on_free_month,
        "grace": chat.lines.on_grace,
        "gratis": chat.lines.on_gratis,
    }[plan["reason"]]
    return line.format(day=chat.day(plan["ends_on"]))


def _what_is_left(chat: PlanChat, plan: PlanJson) -> list[str]:
    """Today's questions, never more than the month still has, then the month's."""
    questions, receipts = plan["questions"]["left"], plan["receipts"]["left"]
    today = min(questions, plan["questions_today"]["left"])
    month = chat.lines.left_receipts if plan["plan"] == "gratis" else chat.lines.left_month
    return [
        chat.lines.left_today.format(questions=today),
        month.format(questions=questions, receipts=receipts),
    ]


def _way_to_pribadi(chat: PlanChat, plan: PlanJson, mine: MyPlanRequestJson) -> str:
    """With no request open: how to sign up or renew."""
    if not mine["can_pay"]:
        return chat.lines.not_open_yet
    if not mine["has_email"]:
        return chat.lines.needs_email.format(web=chat.web_word)
    line = chat.lines.to_sign_up if plan["plan"] == "gratis" else chat.lines.to_renew
    return line.format(web=chat.web_word)


def _next_step(chat: PlanChat, request: PlanRequestJson) -> list[str]:
    """What an open request waits for. An approval's lines are the same as its notice, so a
    WhatsApp reply that carries both says them once (due_notices.without_repeats)."""
    lines = chat.lines
    if request["state"] == "proof_sent":
        return [lines.checking]
    if request["state"] == "rejected":
        return [rejected_text(chat.language, request["reject_reason"] or "")]
    if request["state"] == "approved" and request["code"] is not None:
        by_itself = lines.starts_by_itself.format(day=chat.day(request["starts_by"]))
        return [lines.approved, code_message(request["code"]), by_itself]
    amount = money(request["amount_minor"], request["currency"])
    return [lines.to_pay.format(months=request["months"], amount=amount, web=chat.web_word)]


def plan_notice(notice: PlanNoticeJson, language: Language) -> list[str]:
    """What a WhatsApp-only person hears with their next reply, as Telegram says it at once."""
    lines = PLAN_LINES[language]
    if notice["state"] == "approved" and notice["code"] is not None:
        return [lines.approved, code_message(notice["code"])]
    if notice["state"] == "rejected":
        return [rejected_text(language, notice["reason"] or "")]
    return [lines.active.format(day=written_day(notice["active_until"], language))]


async def send_proof(chat: PlanChat, upload: Upload) -> tuple[bool, list[str]]:
    """Whether the proof was kept, and what to say."""
    try:
        refused = await chat.payments.send_proof(chat.user_id, upload)
    except httpx.HTTPError:
        return False, [chat.lines.proof_failed.format(web=chat.web_word)]
    if refused is None:
        return True, [chat.lines.proof_kept]
    if refused.reason in ("already_approved", "no_open_request"):  # it changed meanwhile
        status = await plan_status(chat)
        return False, status or [chat.lines.question_gone]
    return False, [_proof_refused(chat, refused)]


def _proof_refused(chat: PlanChat, refused: Refused) -> str:
    if refused.reason == "too_many_files":
        return chat.lines.too_many_proofs
    if refused.reason == "frozen":
        return LINES[chat.language].frozen
    if refused.status_code == TOO_LARGE:
        return chat.lines.proof_too_large
    if refused.status_code == UNSUPPORTED:
        return chat.lines.proof_unusable.format(web=chat.web_word)
    return chat.lines.proof_failed.format(web=chat.web_word)
