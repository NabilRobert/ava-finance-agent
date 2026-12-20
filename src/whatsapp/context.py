"""What every part of the WhatsApp chat shares: Ava, WAHA, what's remembered, the limits,
and the words for one person in their language (D69)."""

from dataclasses import dataclass, field

from ava.whatsapp_people import WebWay
from ava_client import AvaClient
from ava_client.whatsapp import WhatsApp
from bot import replies
from bot.language import LANGUAGES, Language
from bot.lines import Lines
from whatsapp.admin_notice import NewcomerNotice
from whatsapp.chat_state import ChatState
from whatsapp.gateway import Gateway
from whatsapp.limits import ChatLimits
from whatsapp.lines import LINES, WhatsAppLines
from whatsapp.words import Word, shown

CHANNEL = "whatsapp"  # where Yosan's Ask thread and entries say a message came from (D37, D63)
DEFAULT_LANGUAGE: Language = "en"  # as the bot, for a language Ava doesn't know


@dataclass
class ChatContext:
    client: AvaClient
    gateway: Gateway
    web_url: str
    newcomers: NewcomerNotice  # the admin hears of a web sign-up let in here (D87)
    state: ChatState = field(default_factory=ChatState)
    limits: ChatLimits = field(default_factory=ChatLimits)

    @property
    def whatsapp(self) -> WhatsApp:
        return WhatsApp(self.client)


@dataclass(frozen=True)
class Voice:
    """One person's words: the bot's lines, WhatsApp's own, and the typed words to show."""

    language: Language
    web_way: WebWay = WebWay.LINK  # how "web" signs them in; NONE leaves the web out (D87)

    @property
    def has_web_link(self) -> bool:
        return self.web_way is not WebWay.NONE

    @property
    def bot(self) -> Lines:
        return replies.LINES[self.language]

    @property
    def own(self) -> WhatsAppLines:
        return LINES[self.language]

    def word(self, word: Word) -> str:
        return shown(word, self.language)


def voice_for(language: str | None, web_way: WebWay = WebWay.LINK) -> Voice:
    for known in LANGUAGES:
        if language == known:
            return Voice(known, web_way)
    return Voice(DEFAULT_LANGUAGE, web_way)
