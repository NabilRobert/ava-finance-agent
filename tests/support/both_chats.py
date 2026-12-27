"""One person on Telegram and one on WhatsApp who get the same messages, for the tests that
hold the two chats together (D119)."""

import uuid
from dataclasses import dataclass

from ..conftest import Databases
from .bot_conversation import Conversation
from .fake_telegram import last_buttons
from .whatsapp_talk import Talk


@dataclass
class BothChats:
    databases: Databases
    telegram: Conversation
    telegram_user: uuid.UUID
    whatsapp: Talk
    whatsapp_user: uuid.UUID
    lid: str

    async def say(self, text: str) -> tuple[str, str]:
        """What each chat answered last to the same message: Telegram, then WhatsApp."""
        await self.telegram.person.say(text)
        return self.telegram.seen()[-1], (await self.whatsapp.say(self.lid, text))[-1]

    async def answer(self, button: str, word: str) -> tuple[str, str]:
        """The same answer on each chat: the first button starting so, and the typed word."""
        buttons = last_buttons(self.telegram.session)
        await self.telegram.person.tap(next(b for b in buttons if b.startswith(button)))
        return self.telegram.seen()[-1], (await self.whatsapp.say(self.lid, word))[-1]

    async def answer_question(self, is_holding: bool) -> None:
        """Answers "spending, or something you own?" on both chats."""
        buttons = [b for b in last_buttons(self.telegram.session) if b.startswith("soh:")]
        spending, holding = buttons
        await self.telegram.person.tap(holding if is_holding else spending)
        await self.whatsapp.say(self.lid, "2" if is_holding else "1")

    @property
    def people(self) -> tuple[uuid.UUID, uuid.UUID]:
        return self.telegram_user, self.whatsapp_user
