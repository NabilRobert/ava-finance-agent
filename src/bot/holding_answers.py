"""How a message is read as a holding, and what Yosan's answers about one mean, in words both
chats say (D55, D119).

Telegram (bot/assets.py) and WhatsApp (whatsapp/holding_drafts.py) ask the same routes of
Yosan and tell the person the same thing for the same answer: these functions pick the
line, and each chat only sends it.
"""

import time
from collections.abc import Mapping
from typing import Final, Literal

import httpx

from ava.metadata.vocabulary import HoldingSide
from ava.parsing.holdings import HoldingRead, OwnKinds, read_holding
from ava_client import AvaClient
from ava_client.holding_types import CustomKindResponse
from ava_client.holdings import Holdings, is_assets_off
from bot import replies
from bot.asset_lines import ASSET_LINES
from bot.frozen import is_frozen
from bot.known_kinds import MAX_KEPT_PEOPLE, KnownKinds
from bot.language import Language
from bot.people import keep_newest

SENSITIVE: Final = "sensitive_number"  # Yosan's answer to a card or account number


async def kinds_for_reading(
    client: AvaClient, kept_kinds: dict[str, KnownKinds], user_id: str
) -> OwnKinds:
    """The person's own kinds' names and sides; none with assets off.

    Assets are checked first, so someone with them off makes no kinds call (Yosan would
    refuse it). Only Yosan's list itself is kept, never a refusal or an error: a kept empty
    answer hid their kinds for minutes after assets were switched on again (bug 122). Yosan
    unreachable reads as none, not kept, so the message still goes on as an entry."""
    now = time.monotonic()
    known = kept_kinds.get(user_id)
    if known is not None and known.is_fresh(now):
        return known.kinds
    holdings = Holdings(client)
    try:
        if not await holdings.is_on(user_id):
            return ()
        listed = await holdings.kinds(user_id)
    except httpx.HTTPError:  # a timeout, or Yosan down: the entry needs no kinds
        return ()
    if "custom" not in listed:  # a refusal or an error: nothing to keep
        return ()
    custom: list[CustomKindResponse] = listed["custom"]
    kinds = tuple((str(each["name"]), HoldingSide(each["side"])) for each in custom)
    keep_newest(kept_kinds, user_id, KnownKinds(now, kinds), MAX_KEPT_PEOPLE)
    return kinds


async def read_as_holding(
    client: AvaClient, kept_kinds: dict[str, KnownKinds], user_id: str, text: str
) -> HoldingRead | Literal["ask_kind"] | None:
    """The holding this message is for this person, ASK_KIND when it could be spending too,
    or None: no holding, or their assets are off. A message with no holding word may still
    name one of their own kinds (D61)."""
    read = read_holding(text)
    if read is None:
        read = read_holding(text, own_kinds=await kinds_for_reading(client, kept_kinds, user_id))
    if read is None or not await Holdings(client).is_on(user_id):
        return None
    return read


def not_drafted_line(answer: Mapping[str, object], language: Language) -> str | None:
    """Why a message made no holding draft; None when it's no holding after all, or assets
    are off: an entry or a question, as before."""
    if answer.get("status") == SENSITIVE:
        return replies.LINES[language].sensitive
    if answer.get("reason") == "too_many_holdings":
        return ASSET_LINES[language].too_many
    if is_frozen(answer):  # paused at their request (D102)
        return replies.LINES[language].frozen
    if answer.get("reason") == "rate_limited":
        return replies.LINES[language].slow_down
    return None


def unchanged_line(answer: Mapping[str, object], language: Language) -> str:
    """Why a change left no card: assets off, the account frozen (D102), or "gone"."""
    if is_assets_off(answer):
        return ASSET_LINES[language].assets_off
    if is_frozen(answer):
        return replies.LINES[language].frozen
    return ASSET_LINES[language].gone


def unsaved_line(answer: Mapping[str, object], language: Language) -> str:
    """Why a holding draft wasn't saved."""
    lines = ASSET_LINES[language]
    if answer.get("reason") == "too_many_holdings":
        return lines.too_many
    if answer.get("reason") == "unit_not_for_holding":
        return lines.other_unit
    return unchanged_line(answer, language)


def saved_text(card: str, language: Language) -> str:
    """The saved holding: its card with "Saved." in place of the question it asked."""
    _question, _, content = card.partition("\n")
    return f"{ASSET_LINES[language].saved}\n{content}"
