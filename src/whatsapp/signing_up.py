"""Signing up in the WhatsApp chat, as a Telegram newcomer does (D89, D78).

A chat no account owns is shown the agreement's summary, with two choices: "setuju" (or
"ya") accepts it and opens the account at once, or "HUBUNGKAN <code>" connects an account
the person already has (connecting.py). Ava keeps nothing until "setuju". Then the admin
is told in Telegram, with Block, and the person hears what they can do.

Someone already in who owes a newer agreement is shown it the same way, headed by what
changed, since a WhatsApp-only person can't read it on the web or Telegram.

The service remembers which version each chat was shown (chat_state.py), so "setuju"
accepts that text. If the agreement changed in between, Ava refuses it and the new one is
shown. After a restart the service has forgotten, and the summary is shown again.
"""

import httpx

from ava.whatsapp_terms import NOTICE_VERSION as TERMS_VERSION
from bot.agreement import RENEWED, newest_change, terms_url
from bot.language import Language
from whatsapp.chat_state import AgreementShown
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import Sender
from whatsapp.words import Word

CONFLICT = 409  # Ava's answer when the agreement changed after it was shown


async def show_agreement(
    context: ChatContext, sender: Sender, language: Language, is_renewal: bool = False
) -> list[str]:
    """The summary and the choices in one message, or "not ready" while the operator isn't
    set. One message, since the strangers' share counts replies: two would let strangers
    use the whole sending pace, which is what gets a number banned (D70)."""
    voice = Voice(language)
    try:
        agreement = await context.client.agreement(language)
    except httpx.HTTPStatusError:
        return [voice.sign_up.unavailable]  # Yosan shows no agreement naming nobody
    version = int(agreement["version"])
    shown = AgreementShown(version, TERMS_VERSION, language)
    context.state.show_agreement(sender.whatsapp_id, shown)
    summary = _summary(voice, version, terms_url(context.web_url), is_renewal)
    return [f"{summary}\n\n{_choices(voice, is_renewal)}"]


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


async def accept(context: ChatContext, sender: Sender, shown: AgreementShown) -> list[str]:
    """ "setuju" after the summary: a new account, or the newer version accepted."""
    voice = Voice(shown.language)
    signed = await context.whatsapp.sign_up((sender.whatsapp_id, sender.phone), shown)
    if signed["http_status"] == CONFLICT:
        return await show_agreement(context, sender, shown.language)
    if signed["status"] == "taken":
        return [voice.sign_up.taken.format(connect=voice.word(Word.CONNECT).upper())]
    accepted = voice.sign_up.accepted.format(version=shown.version)
    if signed["status"] != "joined":
        return [accepted]  # someone already in, now on the newer version
    await context.newcomers.tell(str(signed["user_id"]))
    return [accepted, voice.sign_up.welcome]
