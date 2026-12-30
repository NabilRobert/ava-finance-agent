"""What a message about a plan is answered with (D129, D132 to D134).

WhatsApp (whatsapp/plan_messages.py) takes the code and the proof with it. Telegram takes no
payment (D140), so plan_messages.py uses only the plan's status and the look at an open
request, with a next step of its own. Everything here answers None when the message isn't
about a plan after all, or while plans are off, and the caller then treats it as on any
other day.

1. A code ("PAKET 48213") is tried before anything else reads the message, so it can't
   become an entry or the answer to an older question.
2. "paket" and "sudah transfer" are read last, only where the message would have become a
   question for the model. So an amount waiting for its name can still be named "paket".
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import httpx

from ava.parsing.payment_words import read_payment_text
from ava.parsing.plan_words import is_plan_word, read_bare_code, read_plan_code
from ava.plans.plan_on import GRACE
from ava_client import AvaClient, Upload
from ava_client.payments import (
    MyPlanRequestJson,
    PlanJson,
    PlanPayments,
    PlanRequestJson,
    Refused,
)
from ava_client.whatsapp_notices import PlanNoticeJson
from bot.frozen_lines import still_frozen
from bot.language import Language
from bot.plan_lines import (
    PLAN_LINES,
    PlanLines,
    approved_lines,
    on_deletion_day,
    rejected_text,
    written_day,
)
from bot.plan_standing import (
    do_paid_days_follow,
    has_paid_days,
    is_frozen_for_not_paying,
    is_open_by_approval,
)
from bot.replies import LINES, money
from bot.support_lines import SUPPORT_LINES, with_support

NOT_FOUND = 404
TOO_LARGE = 413
UNSUPPORTED = 415
OPEN_STATES = frozenset({"waiting_payment", "proof_sent", "rejected", "approved"})


@dataclass(frozen=True)
class SignUpHere:
    """How to sign up and renew in the chat itself (WhatsApp, D148)."""

    to_go_on: str  # for someone who hasn't paid yet
    to_renew: str


@dataclass(frozen=True)
class PlanChat:
    """One person's chat about their plan."""

    client: AvaClient
    user_id: str
    language: Language
    web_word: str  # what brings the web's sign-in link in this chat
    sign_up_here: SignUpHere | None = None  # None: this chat only points to the web (D140)
    support_email: str | None = None  # None: not set, or Telegram (D140)

    @property
    def lines(self) -> PlanLines:
        return PLAN_LINES[self.language]

    @property
    def payments(self) -> PlanPayments:
        return PlanPayments(self.client)

    def day(self, iso_day: str | None) -> str:
        return written_day(iso_day, self.language)


async def reply_to_code(chat: PlanChat, text: str) -> list[str] | None:
    """The answer to a code; None when the message holds none, or plans are off."""
    code = read_plan_code(text) or await own_bare_code(chat, text)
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


async def own_bare_code(chat: PlanChat, text: str) -> str | None:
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


type NextStep = Callable[[PlanChat, PlanRequestJson], list[str]]


def next_step(chat: PlanChat, request: PlanRequestJson) -> list[str]:
    """What an open request waits for. An approval's lines are the same as its notice, so a
    WhatsApp reply that carries both says them once (due_notices.without_repeats)."""
    lines = chat.lines
    if request["state"] == "proof_sent":
        return [lines.checking]
    if request["state"] == "rejected":
        reason = request["reject_reason"] or ""
        return [rejected_text(chat.language, reason, chat.support_email)]
    if request["state"] == "approved" and request["code"] is not None:
        return approved_lines(
            chat.language, request["code"], request["starts_by"], request["active_until"]
        )
    amount = money(request["amount_minor"], request["currency"])
    return [lines.to_pay.format(months=request["months"], amount=amount, web=chat.web_word)]


async def plan_status(chat: PlanChat, step: NextStep = next_step) -> list[str] | None:
    """The plan, its end, what is left and what to do next; None while plans are off."""
    plan = await chat.payments.plan(chat.user_id)
    mine = await chat.payments.mine(chat.user_id)
    if plan is None or mine is None:
        return None
    left = what_is_left(chat.lines, plan)
    request = mine["request"]
    if request is not None and is_open_by_approval(plan, request["state"]):
        # Nothing left to do. The line stands alone, so its notice never repeats it.
        return [
            opened_text(chat.language, request["first_day"], request["active_until"]),
            "\n".join(left),
        ]
    first = "\n".join([_plan_line(chat, plan), *left])
    if request is None or request["state"] not in OPEN_STATES:
        if plan["is_test_user"]:  # never has to pay (D160)
            return [first]
        return [f"{first}\n\n{way_to_pribadi(chat, plan, mine)}"]
    return [first, *step(chat, request)]


def opened_text(language: Language, first_day: str | None, last_day: str | None) -> str:
    """An approval opened the frozen account (D160): open now, and its paid days, ISO dates
    an approved request always has. The same words as the reminder's (ending_lines.py)."""
    return PLAN_LINES[language].active_again.format(
        first_day=written_day(first_day, language), ends_on=written_day(last_day, language)
    )


def _plan_line(chat: PlanChat, plan: PlanJson) -> str:
    # The last day given counts the paid days that follow, so "free until" would be wrong.
    reason = "paid" if do_paid_days_follow(plan) else plan["reason"]
    line = {
        "paid": chat.lines.on_paid,
        "free_month": chat.lines.on_free_month,
        "grace": chat.lines.on_grace,
        # "start" (approved, days to come) is told before this, by is_open_by_approval.
        "unpaid": chat.lines.on_check
        if plan["payment_waiting"] == "check"
        else chat.lines.on_unpaid,
        "test_user": chat.lines.on_test_user,
    }[reason]
    ends_on = plan["ends_on"]
    grace_end = None if ends_on is None else (date.fromisoformat(ends_on) + GRACE).isoformat()
    return line.format(
        day=chat.day(ends_on),
        grace_end=chat.day(grace_end),
        frozen_on=chat.day(plan["frozen_on"]),
        on_deletion_day=on_deletion_day(plan["deleted_on"], chat.language),
    )


def what_is_left(lines: PlanLines, plan: PlanJson) -> list[str]:
    """Today's questions as Ava counts them (3 a day once Pribadi's month is used up), then
    the month's. Nothing while frozen, when no question is answered."""
    if is_frozen_for_not_paying(plan):
        return []
    return [
        lines.left_today.format(questions=plan["questions_today"]["left"]),
        lines.left_month.format(
            questions=plan["questions"]["left"], receipts=plan["receipts"]["left"]
        ),
    ]


def way_to_pribadi(chat: PlanChat, plan: PlanJson, mine: MyPlanRequestJson) -> str:
    """With no request open: how to sign up or renew."""
    if not mine["can_pay"]:
        return chat.lines.not_open_yet
    if not mine["has_email"]:
        return chat.lines.needs_email.format(web=chat.web_word)
    if not mine["has_username"]:  # after the email, as Ava's sign-up asks (payments/requests.py)
        return chat.lines.needs_username
    lines = chat.lines if chat.sign_up_here is None else chat.sign_up_here
    line = lines.to_renew if _is_renewing(plan) else lines.to_go_on
    return line.format(web=chat.web_word)


def _is_renewing(plan: PlanJson) -> bool:
    """Paid days run now, follow, or just ended (D160): a newcomer's free month alone is a
    sign-up, and so is being unpaid."""
    return plan["reason"] != "unpaid" and has_paid_days(plan)


def plan_notice(notice: PlanNoticeJson, language: Language, support_email: str | None) -> list[str]:
    """What a person hears with their next WhatsApp reply (D141)."""
    lines = PLAN_LINES[language]
    if notice["state"] == "approved" and notice["code"] is not None:
        return approved_lines(language, notice["code"], notice["starts_by"], notice["active_until"])
    if notice["state"] == "rejected":
        refused = rejected_text(language, notice["reason"] or "", support_email)
        return [refused, *still_frozen(language, "whatsapp", notice["deleted_on"])]
    if notice["state"] == "undone":
        return [lines.undone, *still_frozen(language, "whatsapp", notice["deleted_on"])]
    return [lines.active.format(day=written_day(notice["active_until"], language))]


async def send_proof(chat: PlanChat, upload: Upload) -> tuple[bool, list[str]]:
    """Whether the proof was kept, and what to say."""
    try:
        refused = await chat.payments.send_proof(chat.user_id, upload)
    except httpx.HTTPError:
        return False, [chat.lines.proof_failed.format(web=chat.web_word)]
    if refused is None:
        line = SUPPORT_LINES[chat.language].payment
        return True, [with_support(chat.lines.proof_kept, line, chat.support_email)]
    if refused.reason in ("already_approved", "no_open_request"):  # it changed meanwhile
        status = await plan_status(chat)
        return False, status or [chat.lines.question_gone]
    return False, [_proof_refused(chat, refused)]


def _proof_refused(chat: PlanChat, refused: Refused) -> str:
    if refused.reason == "too_many_files":
        return chat.lines.too_many_proofs
    if refused.reason == "rate_limited":
        return chat.lines.no_room_for_proofs
    if refused.reason == "frozen":
        return LINES[chat.language].frozen
    if refused.status_code == TOO_LARGE:
        return chat.lines.proof_too_large
    if refused.status_code == UNSUPPORTED:
        return chat.lines.proof_unusable.format(web=chat.web_word)
    return chat.lines.proof_failed.format(web=chat.web_word)
