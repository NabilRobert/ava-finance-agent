"""Connecting a WhatsApp chat to a Yosan account by a code, from the chat's side (D71, W3).

"HUBUNGKAN 482913" asks Ava whose code it is; Yosan answers with the account masked,
"Reply YA", and WhatsApp's clauses (D90), and "YA" connects and accepts them. Ava keeps
the code and who claimed it; the service only remembers that it asked, so the chat's "ya"
connects rather than saves a draft, and that the claim is held, so the newcomer guide asks
for "ya" rather than "setuju" until it's finished or runs out.

A chat no account has connected is shown the agreement instead, to sign up in the chat
(signing_up.py, D89); connecting is for an account the person already has.
"""

from ava.whatsapp.connect import CODE_DIGITS
from ava_client.whatsapp import ClaimStatusName, ConfirmationJson
from bot.agreement import terms_url
from whatsapp.context import ChatContext, Voice, voice_for
from whatsapp.gateway import Sender
from whatsapp.signing_up import wait_for_lid
from whatsapp.words import Typed, Word

GONE = 410


async def claim(context: ChatContext, typed: Typed, sender: Sender) -> list[str]:
    voice = Voice(typed.language)
    limits = context.limits
    if not limits.may_try_code(sender.whatsapp_id):
        if limits.may_say_too_many(sender.whatsapp_id):
            return [voice.own.too_many_codes]
        return []
    assert typed.code is not None  # read_word gives CONNECT only with a code
    if len(typed.code) != CODE_DIGITS:  # a digit short or over: told so, never an entry
        limits.count_wrong_code(sender.whatsapp_id)
        return [voice.own.connect_code_digits] if limits.may_answer_a_wrong_code() else []
    context.state.take_agreement(sender.whatsapp_id)  # connecting, not signing up
    claimed = await context.whatsapp.claim(typed.code, sender.whatsapp_id, sender.phone)
    refused = _refused(context, sender, voice, claimed.get("status"))
    if refused is not None:
        return refused
    if claimed.get("status") != "ask":
        limits.count_wrong_code(sender.whatsapp_id)
        return [_code_failed(context, voice)] if limits.may_answer_a_wrong_code() else []
    context.state.ask_to_connect(sender.whatsapp_id)
    context.state.hold_claim(sender.whatsapp_id)
    yes = voice.word(Word.YES)
    question = voice.own.connect_ask.format(account=claimed["account"], yes=yes)
    return [f"{question}\n\n{_whatsapp_terms(context, voice, yes)}"]


def _refused(
    context: ChatContext, sender: Sender, voice: Voice, status: ClaimStatusName | None
) -> list[str] | None:
    """A claim Ava answered for who the chat is, not for its code being good or wrong: turned
    down, or (moved) the account's own WhatsApp's say-so that finished a move (bug 138);
    None otherwise."""
    if status == "moved":
        return [voice.own.moved]
    if status == "blocked":
        return []  # a deleted blocked person's chat hears nothing (D91)
    if status == "taken":
        return [voice.own.connect_taken]
    if status == "no_lid":
        return wait_for_lid(context, sender, voice)  # the code stays free for a retry
    return None


def _whatsapp_terms(context: ChatContext, voice: Voice, yes: str) -> str:
    """WhatsApp's clauses under the question, so "ya" accepts what it shows (D90)."""
    return voice.sign_up.connect_terms.format(
        yes=yes, whatsapp_terms=voice.sign_up.whatsapp_terms, url=terms_url(context.web_url)
    )


async def confirm(context: ChatContext, sender: Sender, typed_in: Voice) -> list[str]:
    """ "ya" after the question: connected, said in the account's own language."""
    context.state.forget_connect(sender.whatsapp_id)
    context.state.drop_claim(sender.whatsapp_id)  # finished or gone: Ava holds it no more
    confirmed = await context.whatsapp.confirm(sender.whatsapp_id, sender.phone)
    if confirmed["http_status"] == GONE:
        return [_code_failed(context, typed_in)]
    if confirmed["status"] == "move_held":
        return _move_held(context, sender, typed_in, confirmed)
    return await _connected(context, sender, confirmed)


def _move_held(
    context: ChatContext, sender: Sender, voice: Voice, confirmed: ConfirmationJson
) -> list[str]:
    """The account's WhatsApp has to send the same code (bug 138). The claim stays held, so
    a "ya" or "setuju" meanwhile asks again rather than signing this chat up."""
    context.state.hold_claim(sender.whatsapp_id)
    contact = confirmed["operator_contact"]
    shown_contact = f" ({contact})" if contact else ""
    connect = voice.word(Word.CONNECT).upper()
    return [voice.own.move_held.format(connect=connect, contact=shown_contact)]


def _code_failed(context: ChatContext, voice: Voice) -> str:
    """A wrong or used-up code. With web sign-up on, someone signing up on the web is
    pointed back to the Connect page, so they don't sign up a second time in the chat."""
    if not context.is_web_signup_on:
        return voice.own.connect_unknown
    return f"{voice.own.connect_unknown}\n\n{voice.own.connect_unknown_web_sign_up}"


async def confirm_held_claim(
    context: ChatContext, sender: Sender, typed_in: Voice
) -> list[str] | None:
    """A "ya" or "setuju" whose connect question the service forgot (a restart, or a message
    in between) still finishes the connect while Ava holds this chat's claim; None when it
    holds none. "setuju" too, or a chat that sent a code would open a second account."""
    context.state.drop_claim(sender.whatsapp_id)  # finished or gone: Ava holds it no more
    confirmed = await context.whatsapp.confirm(sender.whatsapp_id, sender.phone)
    if confirmed["http_status"] == GONE:
        return None
    context.state.take_agreement(sender.whatsapp_id)
    if confirmed["status"] == "move_held":
        return _move_held(context, sender, typed_in, confirmed)
    return await _connected(context, sender, confirmed)


async def _connected(
    context: ChatContext, sender: Sender, confirmed: ConfirmationJson
) -> list[str]:
    """Connected, in the account's language; a web sign-up let in by this "YA" is a
    newcomer, so the admin hears of it, with Block (D87). An owner with Telegram hears of
    it there at once, with "Not me" (bug 138d)."""
    if confirmed["is_newcomer"]:
        await context.newcomers.tell(confirmed["user_id"], "web_sign_up")
    owner = confirmed.get("owner_telegram")
    if owner is not None:
        await context.owners.tell_whatsapp_connected(owner)
    person = await context.whatsapp.person(sender.whatsapp_id, sender.phone)
    return [voice_for(person.get("language")).own.connected]
