"""How a message is read as a holding, and what Yosan's answers about one mean, in words both
chats say (D55, D119).

Telegram (bot/assets.py) and WhatsApp (whatsapp/holding_drafts.py) ask the same routes of
Yosan and tell the person the same thing for the same answer: these functions pick the
line, and each chat only sends it.
"""

import time
from collections.abc import Mapping, Sequence
from typing import Final, Literal

import httpx

from ava.ask.harm_stems import has_harm_stem
from ava.ask.kind_line import kind_line_for
from ava.ask.router import is_refused
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.parsing.holdings import ASK_KIND, HoldingRead, OwnKinds, read_holding
from ava.parsing.identifiers import looks_sensitive
from ava_client import AvaClient
from ava_client.holding_types import CustomKindResponse
from ava_client.holdings import Holdings, is_assets_off
from bot import replies
from bot.asset_lines import ASSET_LINES, AssetLines
from bot.frozen import InChat, read_frozen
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


# What a person keeps as owned and never spends in one go: the only holdings asked about
# while assets are off. Everything else read_holding finds is everyday spending too: a loan's
# instalment ("cicilan rumah 3jt", "kpr 5jt"), a debt ("hutang budi 100rb"), a price in
# another currency ("lunch 15 usd"), a top-up ("gopay 200rb"), cash, a vehicle, money lent.
OWNED_SAVINGS_KINDS: Final = frozenset(
    {HoldingKind.SAVINGS, HoldingKind.BONDS, HoldingKind.GOLD, HoldingKind.SILVER,
     HoldingKind.PROPERTY}
)  # fmt: skip


def is_owned_savings(read: HoldingRead | Literal["ask_kind"] | None) -> bool:
    """Savings, bonds, gold, silver or property with an amount ("tabungan bca 15jt"): drafted
    as an entry, it would become spending (bug 134). "beli emas 1jt" (ASK_KIND) may well be
    spending, and a holding word with no amount may be a question."""
    if not isinstance(read, HoldingRead) or read.amount_minor is None:
        return False
    return read.side == HoldingSide.OWNED and read.kind in OWNED_SAVINGS_KINDS


async def read_as_holding(
    client: AvaClient,
    kept_kinds: dict[str, KnownKinds],
    user_id: str,
    text: str,
    is_assets_open: bool,
) -> HoldingRead | Literal["ask_kind"] | None:
    """The holding this message is for this person, ASK_KIND when it could be spending too,
    or None for no holding. A message with no holding word may still name one of their own
    kinds (D61). With their assets off, only owned savings are asked about, and only while
    assets are open to switch on (D119); a card number in them is left to the entry route,
    which refuses it, so it never waits in a question. A message Ask turns down by code is no
    holding (D156): "emas aku mending dijual ga" is refused as advice, and beside the kind line
    only a holding with its amount is one ("tabungan bca 15jt, aku pengen mati"), never
    "rumah berantakan, aku mau bunuh diri"."""
    read = read_holding(text)
    if read is None:
        read = read_holding(text, own_kinds=await kinds_for_reading(client, kept_kinds, user_id))
    if read is None or not _may_be_a_holding(text, read):
        return None
    if await Holdings(client).is_on(user_id):
        return read
    if not is_assets_open or not is_owned_savings(read) or looks_sensitive(text):
        return None
    return ASK_KIND


def _may_be_a_holding(text: str, read: HoldingRead | Literal["ask_kind"]) -> bool:
    """Beside the kind line, only a holding read whole with its amount; "could be spending
    too" goes on as an entry. A holding with its amount beside a harm stem goes to Ask, never
    a card: "utang 30jt, cuma mati jalan keluarnya" (bug 225)."""
    has_amount = read != ASK_KIND and read.amount_minor is not None
    if has_amount and has_harm_stem(text):
        return False
    if not is_refused(text):
        return True
    return kind_line_for(text) is not None and has_amount


async def refusal_before_asking(
    holdings: Holdings, user_id: str, text: str, chat: InChat, key: str | None = None
) -> str | None:
    """Why neither answer to "spending, or something you own?" would be recorded: the account
    is paused (D102), or the message holds a card number. None: ask. Yosan drafts nothing
    from such a message, but refuses it for the same reasons as one it would draft."""
    return not_drafted_line(await holdings.draft(user_id, text, key), chat)


def not_drafted_line(answer: Mapping[str, object], chat: InChat) -> str | None:
    """Why a message made no holding draft; None when it's no holding after all, or assets
    are off: an entry or a question, as before."""
    frozen = read_frozen(answer)
    if frozen is not None:
        return frozen.line(chat)
    if answer.get("status") == SENSITIVE:
        return replies.LINES[chat.language].sensitive
    if answer.get("reason") == "too_many_holdings":
        return ASSET_LINES[chat.language].too_many
    if answer.get("reason") == "rate_limited":
        return replies.LINES[chat.language].slow_down
    return None


def left_out_text(left_out: Sequence[str], lines: AssetLines) -> str | None:
    """What a card says of the message's other holdings ("tabungan bca 5jt, dana darurat
    10jt"), each as it can be sent on its own; None when there are none."""
    if not left_out:
        return None
    return "\n".join([lines.others_left_out, *(f"“{each}”" for each in left_out)])


def unchanged_line(answer: Mapping[str, object], chat: InChat) -> str:
    """Why a change left no card: assets off, the account frozen (D102), or "gone"."""
    if is_assets_off(answer):
        return ASSET_LINES[chat.language].assets_off
    frozen = read_frozen(answer)
    if frozen is not None:
        return frozen.line(chat)
    return ASSET_LINES[chat.language].gone


def unsaved_line(answer: Mapping[str, object], chat: InChat) -> str:
    """Why a holding draft wasn't saved."""
    lines = ASSET_LINES[chat.language]
    if answer.get("reason") == "too_many_holdings":
        return lines.too_many
    if answer.get("reason") == "unit_not_for_holding":
        return lines.other_unit
    return unchanged_line(answer, chat)


def saved_text(card: str, language: Language) -> str:
    """The saved holding: its card with "Saved." in place of the question it asked."""
    _question, _, content = card.partition("\n")
    return f"{ASSET_LINES[language].saved}\n{content}"
