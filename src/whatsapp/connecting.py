"""Connecting a WhatsApp chat to a Yosan account by a code, from the chat's side (D71, W3).

"HUBUNGKAN 482913" asks Ava whose code it is; Yosan answers with the account masked and
"Reply YA", and "YA" connects. Ava keeps the code and who claimed it; the service only
remembers that it asked, so the chat's "ya" connects rather than saves a draft.

A chat no account has connected hears how to connect, at most a few times (the bot's
newcomer limit), and nothing else: WhatsApp-first sign-up waits for email codes (2.2).
"""

from whatsapp.context import ChatContext, Voice, voice_for
from whatsapp.gateway import Sender
from whatsapp.words import FALLBACK_LANGUAGE, Typed, Word

GONE = 410


async def claim(context: ChatContext, typed: Typed, sender: Sender) -> list[str]:
    voice = Voice(typed.language)
    limits = context.limits
    if not limits.may_try_code(sender.whatsapp_id):
        if limits.may_say_too_many(sender.whatsapp_id):
            return [voice.own.too_many_codes]
        return []
    assert typed.code is not None  # read_word gives CONNECT only with a code
    claimed = await context.whatsapp.claim(typed.code, sender.whatsapp_id, sender.phone)
    if claimed.get("status") == "taken":
        return [voice.own.connect_taken]
    if claimed.get("status") != "ask":
        limits.count_wrong_code(sender.whatsapp_id)
        return [voice.own.connect_unknown] if limits.may_answer_a_wrong_code() else []
    context.state.ask_to_connect(sender.whatsapp_id)
    question = voice.own.connect_ask.format(account=claimed["account"], yes=voice.word(Word.YES))
    return [question]


async def confirm(context: ChatContext, sender: Sender, typed_in: Voice) -> list[str]:
    """ "ya" after the question: connected, said in the account's own language."""
    context.state.forget_connect(sender.whatsapp_id)
    confirmed = await context.whatsapp.confirm(sender.whatsapp_id)
    if confirmed["http_status"] == GONE:
        return [typed_in.own.connect_unknown]
    if confirmed.get("is_newcomer"):
        await context.newcomers.tell(str(confirmed["user_id"]), str(confirmed["account"]))
    person = await context.whatsapp.person(sender.whatsapp_id, sender.phone)
    return [voice_for(person.get("language")).own.connected]


def stranger(context: ChatContext, sender: Sender, typed: Typed | None) -> list[str]:
    """How to connect, in the language of a word they typed, else Indonesian."""
    if not context.limits.strangers.may_reply(sender.whatsapp_id):
        return []
    return [Voice(typed.language if typed else FALLBACK_LANGUAGE).own.stranger]
