"""Telegram's receipt photo whose caption is only an amount, kept with that amount (D112).

A captioned photo usually brings back a draft, and the photo waits for that draft's ✅
(BotContext.photos). A caption that is only an amount ("25rb") brings back no draft yet:
Ava keeps the amount waiting, and the photo waits with it (bot/waiting_photos.py) until a
message names that amount. Then it moves to the named draft, where ✅ attaches it.
"""

import time

from bot.people import BotContext
from bot.waiting_photos import is_shown


def settle_waiting_photo(
    context: BotContext, user_id: str, draft: dict[str, object], photo: str | None
) -> None:
    """After Ava answered a message: a new wait keeps this message's photo; a cancelled one
    drops it; a shown draft that is the named wait takes the waiting photo."""
    status = draft.get("status")
    now = time.monotonic()
    if status == "needs_name":
        if photo is None:
            context.waiting_photos.drop(user_id)  # an older wait was replaced
        else:
            context.waiting_photos.keep(user_id, draft, photo, now)
        return
    if status == "name_cancelled":
        context.waiting_photos.drop(user_id)
        return
    if not is_shown(draft):
        return  # small talk or a refusal: the amount may still be waiting
    named_photo = context.waiting_photos.take_for(user_id, draft, now)
    if named_photo is not None and photo is None:
        context.photos[str(draft["draft_id"])] = named_photo
