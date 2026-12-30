"""What every part of the WhatsApp chat shares: Ava, WAHA, what's remembered, the limits,
and the words for one person in their language (D69)."""

from dataclasses import dataclass, field

from ava_client import AvaClient
from ava_client.whatsapp import WhatsApp
from bot import replies
from bot.frozen import InChat
from bot.language import Language, offered
from bot.lines import Lines
from whatsapp.admin_notice import LoggedNewcomerNotice, NewcomerNotice
from whatsapp.chat_state import ChatState
from whatsapp.gateway import Gateway
from whatsapp.limits import ChatLimits
from whatsapp.lines import LINES, WhatsAppLines
from whatsapp.owner_notice import LoggedOwnerNotice, OwnerNotice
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
    owners: OwnerNotice = field(default_factory=LoggedOwnerNotice)  # bug 138d
    is_web_signup_on: bool = False  # WEB_SIGNUP_ON (D94): web sign-ups may be connecting
    is_reports_on: bool = False  # REPORTS_ON (D98): "lapor" sends a report or an idea
    is_assets_open: bool = False  # BOT_ASSETS_OPEN (D51): "aset" works, as /aset on Telegram
    support_email: str | None = None  # AVA_OPERATOR_CONTACT; None: no line names it
    is_offer_told: bool = False  # PLANS_START_ON is set: newcomers hear the price (D160)

    @property
    def whatsapp(self) -> WhatsApp:
        return WhatsApp(self.client)


@dataclass(frozen=True)
class Voice:
    """One person's words: the bot's lines, WhatsApp's own, and the typed words to show."""

    language: Language

    @property
    def bot(self) -> Lines:
        return replies.LINES[self.language]

    @property
    def chat(self) -> InChat:
        return InChat(self.language, "whatsapp")

    @property
    def own(self) -> WhatsAppLines:
        return LINES[self.language]

    @property
    def sign_up(self) -> SignUpLines:
        return SIGN_UP_LINES[self.language]

    def word(self, word: Word) -> str:
        return shown(word, self.language)


def voice_for(language: str | None) -> Voice:
    """The person's language when it is offered; English for any other, Japanese too (D154)."""
    for known in offered():
        if language == known:
            return Voice(known)
    return Voice(DEFAULT_LANGUAGE)
