"""A Yosan username in the WhatsApp chat (D144): "username citra" sets it, and the word alone
says it, in the words Telegram uses (bot/username_chat.py).

It answers before any open question and leaves that question open: someone in the middle
of the first setup, a report or a settings change can set a username and carry on. A photo's
caption is never the word: it is the entry it came with.
"""

from ava.parsing.username_words import read_username_word
from bot.username_chat import UsernameChat, username_reply
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage


async def reply_about_username(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str] | None:
    """The answer to the username word; None for any other message."""
    if message.has_media or message.text is None:
        return None
    typed = read_username_word(message.text)
    if typed is None:
        return None
    chat = UsernameChat(context.client, user_id, voice.language, voice.bot.frozen)
    return [(await username_reply(chat, typed)).text]
