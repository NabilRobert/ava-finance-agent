"""A receipt photo whose caption is only an amount waits with that amount for its name (D112).

A captioned photo usually brings back a draft, and the photo waits for that draft's ✅
(BotContext.photos). A caption that is only an amount ("25rb") brings back no draft yet:
Ava keeps the amount waiting and the bot asks what it was for. So the photo is kept for
the person meanwhile, and when their next message names the amount, it moves to the named
draft, where ✅ attaches it as any captioned photo's. Any other answer that ends the wait
drops it.
"""

from typing import Final

from ava.parsing.message import read_message
from bot.people import BotContext, keep_newest

MAX_WAITING_PHOTOS: Final = 200  # people whose photo waits for a name; the oldest go first
SHOWN_STATUSES: Final = frozenset({"draft", "choose_amount"})
# Ava's answers that end the person's waiting amount (ava/entries/name_wait.py): it was
# named, cancelled, replaced by a new bare amount, or ended by a message with an amount.
# The rest leave the photo waiting: a card number refused, a limit or a frozen account keep
# the wait open, and so may "not_an_entry" (small talk is answered as itself while the
# amount still waits). A photo kept after a wait did end is never attached to anything
# else, since only a wait is named by a message with no amount, and the next answer from
# this list or the bound clears it.
WAIT_ENDING_STATUSES: Final = SHOWN_STATUSES | {"needs_name", "name_cancelled", "unreadable"}


def keep_waiting_photo(context: BotContext, user_id: str, file_id: str) -> None:
    """Keeps a photo whose caption was only an amount until that amount is named."""
    keep_newest(context.waiting_photos, user_id, file_id, MAX_WAITING_PHOTOS)


def _is_named(text: str, draft: dict[str, object]) -> bool:
    """Whether this shown draft is the waiting amount, named by `text`. Ava names the wait
    only with a message that has no amount (ava/entries/name_wait.py: reply_to_waiting);
    one with an amount ends the wait and is an entry of its own, with no photo."""
    return draft.get("status") in SHOWN_STATUSES and read_message(text) is None


def settle_waiting_photo(
    context: BotContext, user_id: str, text: str, draft: dict[str, object]
) -> None:
    """After Ava answered `text`: a waiting photo moves to the draft that named its amount,
    and goes once anything else ended the wait."""
    if draft.get("status") not in WAIT_ENDING_STATUSES:
        return
    file_id = context.waiting_photos.pop(user_id, None)
    if file_id is not None and _is_named(text, draft):
        context.photos[str(draft["draft_id"])] = file_id
