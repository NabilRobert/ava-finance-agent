"""The tips a chat may add under a saved entry (D152), most useful first.

Ava picks one (ava/entries/chat_tips.py) and each chat words it in its own language and
with its own word for the thing ("/web" on Telegram, "web" on WhatsApp), so this module
holds only the names, which both chats import. A chat offers the tips it can show, since
some depend on its own settings (reports, assets). No tip is about a paid plan: tips help,
they don't sell.
"""

from enum import StrEnum
from typing import Final


class ChatTip(StrEnum):
    WEB = "web"  # open the dashboard
    THIS_MONTH = "this_month"  # ask "bulan ini"
    LEFT = "left"  # ask "sisa"
    BY_CATEGORY = "by_category"  # ask "per kategori"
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
