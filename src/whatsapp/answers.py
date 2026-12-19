"""Ask on WhatsApp (D69): the whole answer in one message, once Yosan has written it.

Telegram shows the answer growing by editing its message; WhatsApp can't edit, so the
service waits for the end of Ava's stream and sends it once, laid out as the bot lays it
out (src/bot/formatting.py) and rewritten in WhatsApp's marks. The question joins the
person's Ask thread with the `whatsapp` channel, as Telegram's does with `telegram` (D37).
Refusals read as the bot's: waiting, slow down, another language.
"""

from bot.formatting import answer_text
from whatsapp.context import CHANNEL, ChatContext, Voice
from whatsapp.formatting import as_whatsapp


def _refusal(reason: object, voice: Voice) -> str:
    refusals = {
        "awaiting_approval": voice.bot.still_waiting,
        "rate_limited": voice.bot.slow_down,
        "unsupported_language": voice.bot.other_language,  # D41: the model never saw it
    }
    return refusals.get(str(reason), voice.bot.answer_failed)


async def answer(context: ChatContext, user_id: str, question: str, voice: Voice) -> str:
    pieces: list[str] = []
    async for event in context.client.ask(user_id, question, channel=CHANNEL):
        if event.get("type") == "text":
            pieces.append(str(event["text"]))
        elif event.get("type") != "done":
            return _refusal(event.get("reason"), voice)
    written = as_whatsapp(answer_text("".join(pieces), voice.bot))
    return written or voice.bot.answer_failed
