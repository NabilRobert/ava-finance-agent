"""A WhatsApp message that is no typed word and answers no open question (conversation.py):
an edit to the open draft, a number picking an amount, a holding (D119), an entry, or a
question for Ask.
"""

from ava.ask.complaints import asks_to_open_the_web
from ava.ask.kind_line import kind_line_for, kind_line_text
from bot.frozen import is_unpaid
from bot.report_lines import question_too_long, report_lines_in
from bot.typo_lines import GuessedCommand, typo_question
from whatsapp import draft_editing, drafts, plan_messages
from whatsapp.answers import Question, answer
from whatsapp.choice_numbers import read_choice_number
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage
from whatsapp.holding_drafts import AssetTurn, offer_holding
from whatsapp.name_wait import Sent
from whatsapp.words import LARGEST_CHOICE_NUMBER


async def answer_plain(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str]:
    if message.has_media:
        proof = await plan_messages.take_as_proof(context, user_id, message, voice)
        if proof is not None:  # a plan's payment (D133)
            return proof
        holding = await _holding(context, user_id, message, voice)
        if holding is not None:
            return holding
        entry = await drafts.photo_entry(context, user_id, message, voice)
        return [*_kind_line_above(message.text, voice), *entry]  # the caption's (D156)
    if message.text is None:
        return []  # a sticker or a voice note: nothing to read
    about_draft = await _about_open_draft(context, user_id, message.text, voice)
    if about_draft is not None:
        return about_draft
    return await _entry_or_question(context, user_id, message, voice)


async def _entry_or_question(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str]:
    """A holding's card, for someone with assets on (D119); else an entry or a question."""
    holding = await _holding(context, user_id, message, voice)
    return holding or await draft_or_question(context, user_id, message, voice)


async def _holding(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str] | None:
    """The reply to a text or caption that is a holding; None for anything else."""
    if message.text is None:
        return None
    offered = await offer_holding(AssetTurn(context, user_id, message, voice), message.text)
    if offered is None and not context.is_assets_open:
        offered = drafts.closed_assets_reply(message.text, voice)
    if offered is None:
        return None
    return [*_kind_line_above(message.text, voice), *offered]  # a holding beside the line


async def draft_or_question(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str]:
    """The text's draft, its name question when it's a bare amount (D112), or its answer."""
    assert message.text is not None  # the caller checked
    draft = await drafts.draft_from(context, user_id, message)
    is_complaint = draft.get("is_complaint") is True
    # Frozen for not paying, their plan is still answered for: how else would they pay (D160)?
    may_be_about_plan = draft.get("status") == "not_an_entry" or is_unpaid(draft)
    # Never a plan's: the kind line's message (D156) and a complaint (D158), unless it asks
    # how to reach the web (bug 258). Ask answers the rest.
    is_asks = is_complaint and not asks_to_open_the_web(message.text)
    if may_be_about_plan and not is_asks and kind_line_for(message.text) is None:
        about_plan = await plan_messages.reply_about_plan(context, user_id, message, voice)
        if about_plan is not None:  # "paket", "sudah transfer" (D134)
            return about_plan
    if draft.get("status") == "not_an_entry":
        typo = _typo_question(context, user_id, message.text, voice)
        if typo is not None:
            return [typo]
        question = Question(message.text, message.request_key("ask"), message.chat_id, is_complaint)
        return await _ask(context, user_id, question, voice)
    shown = await drafts.shown_new_draft(context, user_id, draft, voice, Sent(typed=message.text))
    # The entry is offered as ever, with the kind line first (D156): this message never
    # reaches Ask, and nothing is recorded of it.
    return [*_kind_line_above(message.text, voice), *shown]


def _typo_question(context: ChatContext, user_id: str, text: str, voice: Voice) -> str | None:
    """ "lapot": which command was meant (D158), last before Ask; None for any other message,
    and while a draft waits for its "ya". "/lapot" gets the help list, as any "/..." does."""
    if context.state.newest_draft(user_id) is not None:
        return None
    shown_as: dict[GuessedCommand, str | None] = {"help": None, "settings": None}
    if context.is_reports_on:
        shown_as["report"] = None
    return typo_question(text, voice.language, shown_as)


def _kind_line_above(text: str | None, voice: Voice) -> list[str]:
    """The kind line as its own message, when the words call for it (D156); else nothing."""
    line = None if text is None else kind_line_text(text, voice.language)
    return [] if line is None else [line]


async def answer_kind_line_first(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str] | None:
    """A text whose words call for the kind line (D156), before any open question, an edit to
    the open draft, an amount picked or the holding step: an entry with the line first, or
    Ask's line. None for any other message. What waited goes on waiting."""
    if message.has_media or message.text is None or kind_line_for(message.text) is None:
        return None
    holding = await _holding(context, user_id, message, voice)  # only with its amount
    return holding or await draft_or_question(context, user_id, message, voice)


async def _ask(context: ChatContext, user_id: str, question: Question, voice: Voice) -> list[str]:
    """A question past Ask's limit, shorter than a message's, is told so (bug hunt 115)."""
    too_long = question_too_long(question.text, report_lines_in(voice.language))
    if too_long is not None:
        return [too_long]
    return [await answer(context, user_id, question, voice)]


async def _about_open_draft(
    context: ChatContext, user_id: str, text: str, voice: Voice
) -> list[str] | None:
    """An edit after "ubah" (D109), or a number picking an amount; None for anything else."""
    edited = await draft_editing.reply_in_edit(context, user_id, text, voice)
    if edited is not None:
        return edited
    return await _picked_amount(context, user_id, text, voice)


async def _picked_amount(
    context: ChatContext, user_id: str, text: str, voice: Voice
) -> list[str] | None:
    """A bare number while Yosan asks which amount: the choice, or the choices again for a
    small number past them ("3" of two would be an entry of Rp 3). None for anything else,
    so a large number is an entry, as a typed number is on Telegram."""
    open_draft = context.state.drafts.get(user_id)
    number = read_choice_number(text.strip())
    if open_draft is None or not open_draft.amount_choices or number is None:
        return None
    if 1 <= number <= len(open_draft.amount_choices):
        return await drafts.pick_amount(context, user_id, number, open_draft, voice)
    if number <= LARGEST_CHOICE_NUMBER:
        return [open_draft.choices_text]
    return None
