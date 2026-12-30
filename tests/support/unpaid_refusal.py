"""Yosan's refusal of someone frozen for not paying (D160), made up, for the chats' tests."""

from typing import Final

from ava.request.json_types import JsonObject
from ava_client.deletion_day import NamedDayJson

NAMED_DAY: Final = NamedDayJson(
    user_id="00000000-0000-0000-0000-000000000160",
    deleted_on="2027-04-07",
    turned_down_at="2027-03-20T05:00:00+00:00",
)
UNPAID_REFUSAL: Final[JsonObject] = {
    "status": "refused",
    "reason": "unpaid",
    "user_id": NAMED_DAY["user_id"],
    "frozen_on": "2027-03-08",
    "deleted_on": NAMED_DAY["deleted_on"],
    "turned_down_at": NAMED_DAY["turned_down_at"],
}
