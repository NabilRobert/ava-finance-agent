"""Someone paying for a plan in a WhatsApp chat, for the tests of what they are answered."""

from dataclasses import dataclass
from typing import Final

from .ava_client import jpeg
from .plan_chats import PayingPerson
from .whatsapp_fixtures import WahaEvent, photo_event
from .whatsapp_talk import Talk

PAID: Final = "sudah transfer"


@dataclass
class PlanTalk:
    chat: Talk
    lid: str
    person: PayingPerson

    async def say(self, text: str) -> list[str]:
        return await self.chat.say(self.lid, text)

    async def photo(
        self, caption: str = "", later: int = 0, content: bytes | None = None
    ) -> list[str]:
        """A photo sent `later` seconds after now. `content` None: one unlike the last."""
        self.chat.waha.photo = content or jpeg(400 + len(self.chat.waha.requests), 300)
        event: WahaEvent = photo_event(self.lid, caption, "image/jpeg")
        sent_at = event["payload"]["timestamp"]
        assert isinstance(sent_at, int)
        event["payload"]["timestamp"] = sent_at + later
        return await self.chat.send(event)
