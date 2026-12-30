"""Signing up for Pribadi and renewing it in the WhatsApp chat (D148): the length, the
price, and "ya". Telegram only guides, as its terms allow no payment there (D140).

1. "perpanjang" or "daftar pribadi" asks how long; "perpanjang 3 bulan" goes to step 2.
2. The price is said, and only "ya" makes the request, through the route the web uses. If
   the price changed meanwhile, "ya" makes nothing: the new one is said and asked again.
   Someone who gave no contact number is asked for one first (plan_number_step.py, D153).
3. The reply links to the Paket page, where the account to pay to is. It is never in a chat.

The question is for the very next message (plan_state.py: SignUpMemory). While it is open
"ya" is its answer, never a waiting draft's; "simpan" names the draft, so it saves that and
signs nobody up. Ava checks everything again when the request is made, so a request opened
on the web meanwhile, or a message answered twice, can't make a second one.
"""

from typing import Final

import httpx

from ava.parsing.plan_questions import read_plan_length
from ava.parsing.typed_words import normal_word
from ava_client.payments import MyPlanRequestJson, PlanChoiceJson, PlanRequestJson, Refused
from bot import plan_chat
from bot.plan_answers import nothing_to_pay
from bot.plan_lines import PLAN_LINES
from bot.replies import money
from whatsapp import plan_number_step
from whatsapp.choice_numbers import read_choice_number
from whatsapp.plan_state import SignUpQuestion, SignUpStep
from whatsapp.plan_turn import PlanTurn
from whatsapp.web_link import plan_page_link
from whatsapp.words import Typed, Word, is_no

# Spellings of "ya" (words.py) that name a draft: they never sign anybody up.
SAVE_WORDS: Final = frozenset({"simpan", "save", "保存"})
CONFLICT: Final = 409  # Ava's answer when a request's state, or a missing email, forbids it


async def start(turn: PlanTurn, months: int | None) -> list[str] | None:
    """The price of `months`, or which lengths there are; None: none was named. What is in
    the way (no email or username yet, a request already open, no account to pay to) is
    said as "paket" says it, and a test user has nothing to pay (D160). The reply is None
    while plans are off."""
    chat = turn.chat
    plan, mine = await chat.payments.plan(chat.user_id), await chat.payments.mine(chat.user_id)
    if plan is None or mine is None:
        return None
    if plan["is_test_user"]:
        return [nothing_to_pay(chat.language)]
    return await _offer(turn, mine, months)


async def _offer(turn: PlanTurn, mine: MyPlanRequestJson, months: int | None) -> list[str] | None:
    """`start`'s reply, from what Ava just said of the person's plan; None as `start`."""
    if not _can_sign_up(mine):
        return await plan_chat.plan_status(turn.chat)
    choice = _choice_of(mine, months)
    if choice is not None:
        turn.ask(SignUpStep.CONFIRM, choice)
        return [_confirm_text(turn, choice)]
    turn.ask(SignUpStep.LENGTH)
    lengths = _lengths_text(turn, mine["choices"])
    return [lengths if months is None else f"{turn.lines.not_sold} {lengths}"]


async def answer(turn: PlanTurn, question: SignUpQuestion, typed: Typed | None) -> list[str] | None:
    """The reply to an answer; None for any other message, which the caller goes on to read
    as on any other day. When Ava can't be reached the question stays open."""
    try:
        return await _answer(turn, question, typed)
    except httpx.HTTPError:
        return _failed(turn, question)


async def _answer(
    turn: PlanTurn, question: SignUpQuestion, typed: Typed | None
) -> list[str] | None:
    text = turn.message.text or ""
    is_old = question.is_old(turn.context.state.clock())
    if is_no(text, typed):
        is_cancel = typed is not None and typed.word is Word.CANCEL
        if question.offered_number is not None and not is_cancel and not is_old:
            return plan_number_step.ask(turn, question, None)  # "bukan": not that number
        is_made = question.step is SignUpStep.MADE
        web = turn.voice.word(Word.WEB)
        return [turn.lines.to_cancel.format(web=web) if is_made else turn.lines.not_made]
    if typed is not None and typed.word is Word.YES and normal_word(text) not in SAVE_WORDS:
        return await _answer_yes(turn, question, is_old)
    if question.step is SignUpStep.NUMBER:
        about_number = plan_number_step.read_typed(turn, question, is_old)
        if about_number is not None:
            return about_number
    months = None if is_old else _read_length(text, question.step)
    return None if months is None else await start(turn, months)


async def _answer_yes(turn: PlanTurn, question: SignUpQuestion, is_old: bool) -> list[str] | None:
    """ "ya" signs up only for a price just said. One sent twice is told where the request
    stands, so the second can't save a draft that was waiting from before."""
    if question.step is SignUpStep.MADE:
        return None if is_old else await plan_chat.plan_status(turn.chat)
    if is_old:
        return [turn.lines.too_late]
    if question.months is None:  # "ya" says no length
        return await start(turn, None)
    if question.step is SignUpStep.NUMBER and question.offered_number is not None:
        refused = await plan_number_step.save(turn, question.offered_number)
        if refused is not None:
            return await _refused(turn, question, refused)
    return await _make_request(turn, question, question.months)


async def _make_request(turn: PlanTurn, question: SignUpQuestion, months: int) -> list[str] | None:
    """Makes the request at the price "ya" answered, once nothing is left to ask."""
    mine = await turn.chat.payments.mine(turn.chat.user_id)
    if mine is None:  # plans were switched off meanwhile
        return [PLAN_LINES[turn.voice.language].not_open_yet]
    # With something else in the way, such as a request already open, Ava refuses and it is
    # named: "no request was made" would be untrue, and a number would be asked in vain.
    if _can_sign_up(mine):
        changed = await _price_changed(turn, question, mine)
        if changed is not None:
            return changed
        if mine["contact_number"] is None:
            return plan_number_step.ask(turn, question, mine["suggested_number"])
    made = await turn.chat.payments.sign_up(turn.chat.user_id, months)
    if isinstance(made, Refused):
        return await _refused(turn, question, made)
    turn.ask(SignUpStep.MADE)
    return await _made_texts(turn, made)


async def _price_changed(
    turn: PlanTurn, question: SignUpQuestion, mine: MyPlanRequestJson
) -> list[str] | None:
    """What to say instead of making the request when the length's price is no longer the
    one "ya" answered (bug 192): the new price, asked again, or the lengths when it is no
    longer sold. None when it is the same."""
    choice = _choice_of(mine, question.months)
    if choice is None:
        return await _offer(turn, mine, question.months)
    told = (question.amount_minor, question.currency)
    if (choice["amount_minor"], choice["currency"]) == told:
        return None
    turn.ask(SignUpStep.CONFIRM, choice)
    return [f"{turn.lines.price_changed} {_confirm_text(turn, choice)}"]


def _choice_of(mine: MyPlanRequestJson, months: int | None) -> PlanChoiceJson | None:
    """The length on sale for `months`; None when none is, or no length was named."""
    for choice in mine["choices"]:
        if choice["months"] == months:
            return choice
    return None


def _read_length(text: str, step: SignUpStep) -> int | None:
    """The months an answer names. A number alone is a length only as the answer to "how
    long?"; after the price it is an amount, as on any other day."""
    if step is SignUpStep.MADE:
        return None
    number = read_choice_number(normal_word(text)) if step is SignUpStep.LENGTH else None
    return read_plan_length(text) if number is None else number


def _can_sign_up(mine: MyPlanRequestJson) -> bool:
    request = mine["request"]
    is_open = request is not None and request["state"] in plan_chat.OPEN_STATES
    return mine["can_pay"] and mine["has_email"] and mine["has_username"] and not is_open


def _confirm_text(turn: PlanTurn, choice: PlanChoiceJson) -> str:
    return turn.lines.confirm.format(
        months=choice["months"],
        amount=money(choice["amount_minor"], choice["currency"]),
        yes=turn.voice.word(Word.YES),
        cancel=turn.voice.word(Word.CANCEL),
    )


def _lengths_text(turn: PlanTurn, choices: list[PlanChoiceJson]) -> str:
    lines = turn.lines
    rows = [
        lines.length.format(
            months=choice["months"], amount=money(choice["amount_minor"], choice["currency"])
        )
        for choice in choices
    ]
    months = ", ".join(f"*{choice['months']}*" for choice in choices)
    how = lines.length_answer.format(months=months, cancel=turn.voice.word(Word.CANCEL))
    return "\n".join([lines.which_length, *rows, how])


async def _made_texts(turn: PlanTurn, made: PlanRequestJson) -> list[str]:
    """What to pay, then the link to the Paket page and its code. The request is made either
    way, so a link that fails only leaves the word that brings one."""
    amount = money(made["amount_minor"], made["currency"])
    said = turn.lines.made.format(months=made["months"], amount=amount)
    try:
        link = await plan_page_link(turn.context, turn.chat.user_id, turn.voice)
    except httpx.HTTPError:
        return [f"{said}\n{turn.lines.link_failed.format(web=turn.voice.word(Word.WEB))}"]
    return [said, *link]


async def _refused(turn: PlanTurn, question: SignUpQuestion, refused: Refused) -> list[str] | None:
    """Why Ava made no request. A conflict is one of `start`'s: "paket" says what to do."""
    if refused.reason == "frozen":
        return [turn.voice.bot.frozen]
    if refused.reason == "rate_limited":
        return [turn.lines.too_many]
    if refused.reason == "needs_contact_number":  # removed on the web since it was read
        return await start(turn, question.months)
    if refused.status_code == CONFLICT:
        return await plan_chat.plan_status(turn.chat)
    if refused.status_code == plan_chat.NOT_FOUND:  # plans were switched off meanwhile
        return [PLAN_LINES[turn.voice.language].not_open_yet]
    return _failed(turn, question)


def _failed(turn: PlanTurn, question: SignUpQuestion) -> list[str]:
    turn.context.state.sign_ups.ask(turn.message.chat_id, question)
    return [turn.lines.failed]
