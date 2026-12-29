"""The one-time sign-in link and its code in a WhatsApp chat (D30, D77, D118), opening Home or
another of the web's pages (D120)."""

from bot.replies import WebPage, signin_address
from whatsapp.context import ChatContext, Voice
from whatsapp.words import Word


async def signin_link(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    """The same link and code as Telegram's /web, for anyone let in."""
    return await _link_to(context, user_id, voice, WebPage.HOME, Word.WEB)


async def sheet_page_link(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    """The same, opening the Google Sheet page once they are signed in."""
    return await _link_to(context, user_id, voice, WebPage.SHEET, Word.SHEET)


async def plan_page_link(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    """The same, opening the Paket page, where the account to pay to is (D148)."""
    return await _link_to(context, user_id, voice, WebPage.PLAN, Word.WEB)


async def _link_to(
    context: ChatContext, user_id: str, voice: Voice, page: WebPage, ask_again: Word
) -> list[str]:
    """The code is a message of its own: WhatsApp has no copy button and copies whole
    messages, and one of the two passed on alone signs nobody in."""
    link = await context.client.signin_link(user_id)
    address = signin_address(context.web_url, link, page)
    return [voice.own.signin_link.format(link=address, web=voice.word(ask_again)), link.code]
