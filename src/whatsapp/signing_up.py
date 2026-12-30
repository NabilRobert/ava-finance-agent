"""Signing up in the WhatsApp chat, as a Telegram newcomer does (D89, D78).

A chat no account owns is shown the agreement's summary inside the newcomer guide
(newcomer_guide.py): what Yosan is and two ways in. "setuju" (or "ya") accepts it and opens
the account at once, or "HUBUNGKAN <code>" connects an account the person already has
(connecting.py). Ava keeps nothing until "setuju". Then the admin is told in Telegram, with
Block, and the person hears what they can do.

Someone already in who owes a newer agreement is shown it the same way, headed by what
changed, since a WhatsApp-only person can't read it on the web or Telegram. Someone who
owes only WhatsApp's clauses (D90) is shown those alone, under a heading of their own.

The service remembers which version each chat was shown (chat_state.py), so "setuju"
accepts that text. If the agreement changed in between, Ava refuses it and the new one is
shown. After a restart the service has forgotten, and the summary is shown again.
"""

import httpx

from ava.whatsapp.terms import NOTICE_VERSION as TERMS_VERSION
from ava_client.whatsapp import SignUpStatusName
from bot.agreement import RENEWED, newest_change, terms_url
from bot.language import Language
from bot.offer_lines import whatsapp_offer
from whatsapp import first_setup
from whatsapp.chat_state import AgreementShown
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import Sender
from whatsapp.newcomer_guide import (
    claim_waiting_text,
    guide_text,
    is_reminder_due,
    reminder_text,
)
from whatsapp.waha import PHONE_SUFFIX
from whatsapp.words import Word

CONFLICT = 409  # Ava's answer when the agreement changed after it was shown


async def guide_newcomer(
    context: ChatContext, sender: Sender, language: Language, has_sent_an_entry: bool
) -> list[str]:
    """A stranger's reply, in one message (D70): the whole guide with the summary, or, soon
    after it while that summary still waits for "setuju", a short reminder. Ava is asked
    for the agreement only when it is shown, so "setuju" accepts what was shown. While a
    code they sent is held, they're told "ya" finishes connecting it instead."""
    voice = Voice(language)
    if context.state.is_claim_held(sender.whatsapp_id):
        return [claim_waiting_text(voice, has_sent_an_entry)]  # "ya" connects, not "setuju"
    if is_reminder_due(context.state, sender.whatsapp_id, language):
        return [reminder_text(voice, has_sent_an_entry)]
    shown = await _remember_shown(context, sender, language, is_terms_only=False)
    if shown is None:
        return [voice.sign_up.unavailable]  # Yosan shows no agreement naming nobody
    context.state.mark_guided(sender.whatsapp_id)
    summary = _summary(voice, shown.version, terms_url(context.web_url), is_renewal=False)
    offer = whatsapp_offer(language) if context.is_offer_told else None
    return [guide_text(voice, summary, has_sent_an_entry, offer)]


async def show_agreement(
    context: ChatContext, sender: Sender, language: Language, is_renewal: bool = False
) -> list[str]:
    """The summary and the choices in one message, or "not ready" while the operator isn't
    set: for someone in who owes a newer agreement, and again when it changed before
    "setuju". One message, since the strangers' share counts replies: two would let
    strangers use the whole sending pace, which is what gets a number banned (D70)."""
    voice = Voice(language)
    shown = await _remember_shown(context, sender, language, is_terms_only=False)
    if shown is None:
        return [voice.sign_up.unavailable]  # Yosan shows no agreement naming nobody
    summary = _summary(voice, shown.version, terms_url(context.web_url), is_renewal)
    return [f"{summary}\n\n{_choices(voice, is_renewal)}"]


async def show_terms(context: ChatContext, sender: Sender, language: Language) -> list[str]:
    """WhatsApp's clauses alone, for someone in who accepted the agreement before they
    existed (D90): new to them is the clauses, not the agreement."""
    voice = Voice(language)
    if await _remember_shown(context, sender, language, is_terms_only=True) is None:
        return [voice.sign_up.unavailable]
    notice = voice.sign_up.terms_notice.format(
        whatsapp_terms=voice.sign_up.whatsapp_terms, url=terms_url(context.web_url)
    )
    return [f"{notice}\n\n{_choices(voice, is_renewal=True)}"]


async def _remember_shown(
    context: ChatContext, sender: Sender, language: Language, is_terms_only: bool
) -> AgreementShown | None:
    """Notes what this chat is shown, so "setuju" accepts that; None while the operator
    isn't set, when Ava has no agreement to show."""
    try:
        agreement = await context.client.agreement(language)
    except httpx.HTTPStatusError:
        return None
    shown = AgreementShown(int(agreement["version"]), TERMS_VERSION, language, is_terms_only)
    context.state.show_agreement(sender.whatsapp_id, shown)
    return shown


def _choices(voice: Voice, is_renewal: bool) -> str:
    """A stranger may accept or connect an account they have; someone already in accepts."""
    agree = voice.word(Word.AGREE)
    if is_renewal:
        return voice.sign_up.renew.format(agree=agree)
    return voice.sign_up.choose.format(agree=agree, connect=voice.word(Word.CONNECT).upper())


def _summary(voice: Voice, version: int, url: str, is_renewal: bool) -> str:
    """The summary, its heading in bold; someone already in reads what changed first."""
    summary = voice.sign_up.summary.format(
        version=version,
        url=url,
        delete=voice.word(Word.DELETE).upper(),
        whatsapp_terms=voice.sign_up.whatsapp_terms,
    )
    heading, _newline, points = summary.partition("\n")
    if not is_renewal:
        return f"*{heading}*\n{points}"
    renewed = RENEWED[voice.language].format(version=version)
    change = newest_change(version, voice.language)
    return f"*{renewed}*\n{change}\n\n{points}" if change else f"*{renewed}*\n{points}"


def take_shown_agreement(context: ChatContext, sender: Sender) -> AgreementShown | None:
    """The agreement shown to this chat, taken. Also one shown under its number while WAHA
    had no LID for it (wait_for_lid), so the "setuju" sent once the LID arrives accepts it
    rather than bringing the guide round again (bug hunt 118)."""
    shown = context.state.take_agreement(sender.whatsapp_id)
    if shown is None and sender.phone is not None:
        shown = context.state.take_agreement(f"{sender.phone}{PHONE_SUFFIX}")
    return shown


def _refused(
    context: ChatContext, sender: Sender, shown: AgreementShown, status: SignUpStatusName
) -> list[str] | None:
    """What a "setuju" Ava turned down hears; None when it wasn't turned down."""
    voice = Voice(shown.language)
    if status == "blocked":
        return []  # listed after the summary was shown (D91): nothing kept, nothing said
    if status == "taken":
        return [voice.sign_up.taken.format(connect=voice.word(Word.CONNECT).upper())]
    if status == "no_lid":
        context.state.show_agreement(sender.whatsapp_id, shown)  # the next "setuju" retries
        return wait_for_lid(context, sender, voice)
    return None


def wait_for_lid(context: ChatContext, sender: Sender, voice: Voice) -> list[str]:
    """WAHA knows no LID for this chat yet, so nothing is kept (bug hunt 115): "wait, then
    send again", within its own limit; silence past it."""
    if context.limits.may_say_wait_for_lid(sender.whatsapp_id):
        return [voice.sign_up.no_lid_yet]
    return []


async def accept(context: ChatContext, sender: Sender, shown: AgreementShown) -> list[str]:
    """ "setuju" after the summary: a new account, or the newer version accepted."""
    voice = Voice(shown.language)
    signed = await context.whatsapp.sign_up((sender.whatsapp_id, sender.phone), shown)
    if signed["http_status"] == CONFLICT:
        return await show_agreement(context, sender, shown.language)
    refused = _refused(context, sender, shown, signed["status"])
    if refused is not None:
        return refused
    if shown.is_terms_only:
        return [voice.sign_up.terms_accepted]  # the agreement they had adds no new row
    accepted = voice.sign_up.accepted.format(version=shown.version)
    if signed["status"] != "joined":
        return [accepted]  # someone already in, now on the newer version
    user_id = str(signed["user_id"])
    # Opened before the admin's notice is awaited, so a quick "1" finds the question open.
    # The welcome comes once the setup is answered (first_setup.py, D43).
    question = first_setup.start_setup(context, user_id, shown.language)
    await context.newcomers.tell(user_id, "whatsapp_chat")
    # One message, so the strangers' share and the sending pace count one reply (D70).
    return [f"{accepted}\n\n{question}"]
