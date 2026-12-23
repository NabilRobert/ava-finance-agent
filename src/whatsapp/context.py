"""What every part of the WhatsApp chat shares: Ava, WAHA, what's remembered, the limits,
and the words for one person in their language (D69)."""

from dataclasses import dataclass, field

from ava_client import AvaClient
from ava_client.whatsapp import WhatsApp
from bot import replies
from bot.language import LANGUAGES, Language
from bot.lines import Lines
from whatsapp.admin_notice import LoggedNewcomerNotice, NewcomerNotice
from whatsapp.chat_state import ChatState
from whatsapp.gateway import Gateway
from whatsapp.limits import ChatLimits
from whatsapp.lines import LINES, WhatsAppLines
from whatsapp.sign_up_lines import SIGN_UP_LINES, SignUpLines
from whatsapp.words import Word, shown

CHANNEL = "whatsapp"  # where Yosan's Ask thread and entries say a message came from (D37, D63)
DEFAULT_LANGUAGE: Language = "en"  # as the bot, for a language Ava doesn't know


@dataclass
class ChatContext:
    client: AvaClient
    gateway: Gateway
    web_url: str
    state: ChatState = field(default_factory=ChatState)
    limits: ChatLimits = field(default_factory=ChatLimits)
    newcomers: NewcomerNotice = field(default_factory=LoggedNewcomerNotice)  # D89
    is_web_signup_on: bool = False  # WEB_SIGNUP_ON (D94): web sign-ups may be connecting
    is_reports_on: bool = False  # REPORTS_ON (D98): "lapor" sends a report or an idea

    @property
    def whatsapp(self) -> WhatsApp:
        return WhatsApp(self.client)


@dataclass(frozen=True)
class Voice:
    """One person's words: the bot's lines, WhatsApp's own, and the typed words to show."""

    language: Language
    has_web_link: bool = True  # False while "web" can't give them a link (no Telegram yet)
    has_email: bool = False  # a sign-in email: with no link, "web" points to email sign-in

    @property
    def bot(self) -> Lines:
        return replies.LINES[self.language]

    @property
    def own(self) -> WhatsAppLines:
        return LINES[self.language]

    @property
    def sign_up(self) -> SignUpLines:
        return SIGN_UP_LINES[self.language]

    def word(self, word: Word) -> str:
        return shown(word, self.language)


def voice_for(language: str | None, has_web_link: bool = True, has_email: bool = False) -> Voice:
    for known in LANGUAGES:
        if language == known:
            return Voice(known, has_web_link, has_email)
    return Voice(DEFAULT_LANGUAGE, has_web_link, has_email)
