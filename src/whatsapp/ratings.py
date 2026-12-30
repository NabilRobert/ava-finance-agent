"""👍 or 👎 on the answer just given (A7 on WhatsApp, D117).

Telegram has buttons under each answer. On WhatsApp the person sends the emoji itself, as
their whole message, right after the answer. Words such as "bagus" are never read as a
rating: they can be about anything. The rating goes to the route Telegram's buttons use, so
it is no question, entry or model call, and the newest thumb is the one kept.

With nothing recent to rate (recent_answers.py), a thumb is answered as any message with no
words is (D112).
"""

import re
from typing import Final

from ava_client.whatsapp import ChatPersonJson
from bot.answers import HTTP_NOT_FOUND, HTTP_OK, THUMBS, Thumb
from bot.frozen import read_frozen_response
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage

# One thumb, or the same one repeated, each in any skin tone and with or without the
# invisible mark some keyboards add to show it as an emoji (U+FE0F).
TONE_AND_MARK: Final = "[\U0001f3fb-\U0001f3ff]?\ufe0f?"
ONLY_A_THUMB: Final = re.compile(f"([👍👎]){TONE_AND_MARK}(?:\\1{TONE_AND_MARK})*")
RATING_OF: Final[dict[str, Thumb]] = {thumb: rating for rating, thumb in THUMBS.items()}


def read_thumb(message: IncomingMessage) -> Thumb | None:
    """The rating a message is, or None for any other. A photo's caption never is one, nor
    a thumb sent as a reply quoting a message: Yosan keeps only the newest answer's request,
    not which message that was, so it can't tell the newest answer from an older one being
    quoted, and a wrong rating is worse than a lost one (bug 140)."""
    if message.has_media or message.text is None or message.is_quoting:
        return None
    found = ONLY_A_THUMB.fullmatch(message.text.strip())
    return None if found is None else RATING_OF[found[1]]


def forget_unless_rating(context: ChatContext, message: IncomingMessage) -> None:
    """Call for every message: one that isn't a thumb ends the chance to rate the answer."""
    if read_thumb(message) is None:
        context.state.answers.forget(message.chat_id)


async def rate_last_answer(
    context: ChatContext, person: ChatPersonJson, message: IncomingMessage, voice: Voice
) -> list[str] | None:
    """Keeps the thumb and says thanks; None when it isn't one or there's nothing to rate."""
    rating = read_thumb(message)
    request_id = context.state.answers.request_id_of(message.chat_id)
    if rating is None or request_id is None:
        return None
    path = f"/v1/questions/{request_id}/feedback"
    user_id = str(person["user_id"])
    body = {"user_id": user_id, "rating": rating}
    response = await context.client.call("POST", path, body=body)
    if response.status_code == HTTP_OK:
        context.state.invitations.settle(user_id, person["today"])
        return [voice.bot.answer_rated]
    frozen = read_frozen_response(response)
    if frozen is not None:
        return [frozen.line(voice.chat)]
    if response.status_code == HTTP_NOT_FOUND:  # gone, or not this person's (bug 150)
        context.state.answers.forget(message.chat_id)
        return [voice.bot.rating_gone]
    return [voice.bot.rating_failed]
