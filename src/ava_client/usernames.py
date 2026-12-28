"""A person's Yosan username through Yosan's API (D144), for the chats: reading it with a
suggestion, and saving one. Each `…Json` mirrors the Pydantic model of the same name in
`ava/api/usernames.py`. Answers come back raw, so the caller can tell a refusal (frozen).
"""

from typing import Literal, TypedDict

import httpx

from ava_client import AvaClient

type SaveOutcome = Literal["set", "same", "already_set", "taken", "invalid", "change_limit"]
type UsernameProblem = Literal[
    "too_short", "too_long", "not_a_letter_first", "bad_characters", "refused"
]


class UsernameResponse(TypedDict):
    username: str | None  # None: not set yet
    suggestion: str  # a free one, worked out now and never saved
    changes_left: int
    next_change_on: str | None  # ISO date a change comes back; None while some are left


class UsernameSavedResponse(TypedDict):
    outcome: SaveOutcome
    username: str | None  # theirs after the save; None while they have none
    problem: UsernameProblem | None  # for invalid
    suggestion: str | None  # a free one, for taken and invalid
    next_change_on: str | None  # for change_limit


def _path(user_id: str) -> str:
    return f"/v1/people/{user_id}/username"


async def read_username(client: AvaClient, user_id: str) -> httpx.Response:
    return await client.call("GET", _path(user_id))


async def save_username(
    client: AvaClient, user_id: str, typed: str, *, only_if_unset: bool = False
) -> httpx.Response:
    """`only_if_unset`: Telegram's suggestion button, which never changes a set username."""
    body: dict[str, object] = {"username": typed, "only_if_unset": only_if_unset}
    return await client.call("POST", _path(user_id), body=body)
