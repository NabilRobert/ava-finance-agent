"""Telling Yosan that a reply naming the deletion day arrived (D160). `NamedDayJson` mirrors
DeletionDayBody in `ava/api/deletion_day.py`; its values come from the refusal as they are."""

from typing import TypedDict

from ava_client import AvaClient


class NamedDayJson(TypedDict):
    user_id: str
    deleted_on: str  # ISO date: the day the reply named
    turned_down_at: str | None  # ISO time; None: no payment was turned down


async def tell_deletion_day(client: AvaClient, named: NamedDayJson) -> None:
    response = await client.call("POST", "/v1/deletion-day/told", body=dict(named))
    response.raise_for_status()
