"""The tips a chat may add under a saved entry (D152), most useful first.

Ava picks one (ava/entries/chat_tips.py) and each chat words it in its own language and
with its own word for the thing ("/web" on Telegram, "web" on WhatsApp), so this module
holds only the names, which both chats import. A chat offers the tips it can show, since
some depend on its own settings (reports, assets). No tip is about a paid plan: tips help,
they don't sell.
"""

from collections.abc import Sequence
from enum import StrEnum
from typing import Annotated, Final, cast

from pydantic import BeforeValidator


class ChatTip(StrEnum):
    WEB = "web"  # open the dashboard
    THIS_MONTH = "this_month"  # ask "bulan ini"
    LEFT = "left"  # ask "sisa"
    BY_CATEGORY = "by_category"  # ask "per kategori"
    SAVING_TIPS = "saving_tips"  # ask "cara hemat" (D156's saving tips)
    ANOTHER_DAY = "another_day"  # "kemarin kopi 20rb"
    RECEIPT_PHOTO = "receipt_photo"  # a photo of a receipt
    CHANGE_CATEGORY = "change_category"  # change one before saving; Yosan remembers it
    DAILY_SUMMARY = "daily_summary"  # turn the daily summary on
    ASSETS = "assets"  # keep track of what you own
    SHEET = "sheet"  # copy entries to a Google Sheet
    REPORT = "report"  # "lapor" a problem
    HELP = "help"  # "bantuan"


# The order a tip is offered in: the web first, then questions, then the rest.
TIP_ORDER: Final[tuple[ChatTip, ...]] = tuple(ChatTip)


def known_tips(offered: object) -> object:
    """The offered tips this Ava knows. A chat newer than it may offer one it doesn't know
    yet (mid-deploy, or a tip added later): that one is left out, never the save (bug 201).
    Anything but a list is passed on, for the model to refuse as before."""
    if not isinstance(offered, list | tuple):
        return offered
    known = {str(tip) for tip in ChatTip}
    # isinstance can't say what the items are: they are the body's JSON, checked one by one.
    items = cast("Sequence[object]", offered)
    return tuple(each for each in items if isinstance(each, str) and each in known)


OfferedTips = Annotated[tuple[ChatTip, ...], BeforeValidator(known_tips)]
