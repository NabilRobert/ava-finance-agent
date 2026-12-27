"""Holdings through Yosan's API (D51, D54, D55): the opt-in, holding drafts, the worth, and
the person's own kinds (D61).

Kept apart from AvaClient, which is at its size limit; it uses the client's own `call`,
so the caller key and a fresh idempotency key go with every request. Each answer is a
TypedDict from holding_types.py, mirroring the Pydantic model of the same name in
src/ava/api/holding_models.py (or src/ava/api/assets.py and holding_deletion.py). Where the
bot tells a refusal apart, a method's answer is a union with it, told apart by a key; where
the bot asks only once Yosan lets the person in, it is the answer alone.
"""

from collections.abc import Mapping
from typing import Literal, Unpack

import httpx

from ava_client import AvaClient
from ava_client.holding_types import (
    AssetsChoiceResponse,
    AssetsChosenResponse,
    AssetsNoticeResponse,
    DeletionAskedResponse,
    DeletionReminderResponse,
    DeletionUndoneResponse,
    DraftNotReadResponse,
    FailedResponse,
    HoldingDeletionResponse,
    HoldingDraftChange,
    HoldingDraftGoneResponse,
    HoldingDraftReadResponse,
    HoldingDraftResponse,
    HoldingKindsResponse,
    HoldingProblemResponse,
    HoldingSavedResponse,
    KindResponse,
    ProblemResponse,
    RefusedResponse,
    StatusResponse,
    WorthResponse,
)

type ChoiceChannel = Literal["bot", "whatsapp"]  # Ava's AgreementChannel, but the web's
IDEMPOTENCY_HEADER = "Idempotency-Key"
ASSETS_OFF = "assets_off"  # Yosan's refusal of any holding request with assets off (D51)


# What each holding request may answer, told apart by a key ("draft_id", "status", ...).
type SwitchAnswer = AssetsChosenResponse | RefusedResponse | ProblemResponse
type DraftAnswer = (
    HoldingDraftReadResponse | DraftNotReadResponse | RefusedResponse | FailedResponse
)
type ChangeAnswer = HoldingDraftResponse | RefusedResponse | ProblemResponse
type ConfirmAnswer = (
    HoldingSavedResponse
    | HoldingDraftGoneResponse
    | HoldingProblemResponse
    | RefusedResponse
    | FailedResponse
)
type DiscardAnswer = StatusResponse | RefusedResponse | ProblemResponse
type KindsAnswer = HoldingKindsResponse | RefusedResponse
type AddKindAnswer = KindResponse | RefusedResponse | ProblemResponse


def is_assets_off(answer: Mapping[str, object]) -> bool:
    """True for Yosan's refusal because the person's assets are switched off."""
    return answer.get("reason") == ASSETS_OFF


class Holdings:
    def __init__(self, client: AvaClient, channel: ChoiceChannel = "bot") -> None:
        """`channel`: where a choice to switch assets on or off is recorded as made."""
        self._client = client
        self._channel: ChoiceChannel = channel

    async def _call(
        self,
        method: str,
        path: str,
        body: dict[str, object] | None = None,
        params: dict[str, str] | None = None,
        key: str | None = None,
    ) -> httpx.Response:
        """`key`: a message's own idempotency key, so its retry gets the first answer back;
        None: a fresh one."""
        headers = None if key is None else {IDEMPOTENCY_HEADER: key}
        return await self._client.call(
            method, path, body=body, params=params, extra_headers=headers
        )

    async def notice(self, language: str) -> AssetsNoticeResponse:
        """The assets notice's current version and text."""
        return (await self._call("GET", "/v1/assets/notice", params={"language": language})).json()

    async def _choice(self, user_id: str) -> AssetsChoiceResponse:
        """Asked only for a person Yosan lets in; a refusal has no `is_on` (read as off) and
        no `notice_version`."""
        return (await self._call("GET", f"/v1/people/{user_id}/assets")).json()

    async def is_on(self, user_id: str) -> bool:
        return bool((await self._choice(user_id)).get("is_on"))

    async def switch(self, user_id: str, is_on: bool, notice_version: int) -> SwitchAnswer:
        body: dict[str, object] = {
            "is_on": is_on,
            "notice_version": notice_version,
            "channel": self._channel,
        }
        return (await self._call("POST", f"/v1/people/{user_id}/assets", body)).json()

    async def draft(self, user_id: str, text: str, key: str | None = None) -> DraftAnswer:
        body: dict[str, object] = {"user_id": user_id, "text": text}
        return (await self._call("POST", "/v1/holdings/drafts", body, key=key)).json()

    async def change(
        self, user_id: str, draft_id: str, **changes: Unpack[HoldingDraftChange]
    ) -> ChangeAnswer:
        """Changes a holding draft before ✅; it comes back to be confirmed again."""
        body: dict[str, object] = {"user_id": user_id, **changes}
        return (await self._call("PATCH", f"/v1/holdings/drafts/{draft_id}", body)).json()

    async def confirm(self, user_id: str, draft_id: str, key: str | None = None) -> ConfirmAnswer:
        path = f"/v1/holdings/drafts/{draft_id}/confirm"
        return (await self._call("POST", path, params={"user_id": user_id}, key=key)).json()

    async def discard(self, user_id: str, draft_id: str) -> DiscardAnswer:
        path = f"/v1/holdings/drafts/{draft_id}"
        return (await self._call("DELETE", path, params={"user_id": user_id})).json()

    async def kinds(self, user_id: str) -> KindsAnswer:
        """The fixed kinds by side and the person's own (`custom`); a refusal with assets off."""
        return (await self._call("GET", f"/v1/people/{user_id}/holdings/kinds")).json()

    async def add_kind(self, user_id: str, name: str, side: str) -> AddKindAnswer:
        """{"kind": {...}}, or {"detail": <why not>}. Yosan picks the look: the next colour in
        turn and the tag icon."""
        body: dict[str, object] = {"name": name, "side": side}
        return (await self._call("POST", f"/v1/people/{user_id}/holdings/kinds", body)).json()

    async def worth(self, user_id: str) -> WorthResponse:
        """Asked once assets are on; a refusal would fail at the caller's first key."""
        return (await self._call("GET", f"/v1/people/{user_id}/worth")).json()

    async def switch_off(self, user_id: str) -> SwitchAnswer:
        """Off, keeping the holdings; recorded under the notice version the person is on."""
        state = await self._choice(user_id)
        return await self.switch(user_id, False, int(state["notice_version"]))

    async def deletion(self, user_id: str) -> HoldingDeletionResponse:
        """What deleting would take (count, since, the day) and any deletion already asked.
        Asked only for a person Yosan lets in; a refusal would fail at the caller's first key."""
        return (await self._call("GET", f"/v1/people/{user_id}/holdings/deletion")).json()

    async def ask_deletion(self, user_id: str) -> DeletionAskedResponse:
        """Assets off now, the holdings deleted after the grace; gives `delete_on`. Asked only
        for a person Yosan lets in; a refusal would fail at the caller's first key."""
        body: dict[str, object] = {"channel": self._channel}
        return (await self._call("POST", f"/v1/people/{user_id}/holdings/deletion", body)).json()

    async def undo_deletion(self, user_id: str) -> bool | None:
        """True when a waiting deletion was cancelled; False when there was none, or it already
        ran. None: Yosan refused, as the person has yet to accept the agreement."""
        path = f"/v1/people/{user_id}/holdings/deletion"
        undone: DeletionUndoneResponse | RefusedResponse = (await self._call("DELETE", path)).json()
        return undone["cancelled"] if "cancelled" in undone else None

    async def due_reminders(self) -> list[DeletionReminderResponse]:
        return (await self._call("GET", "/v1/holdings/deletion-reminders")).json()

    async def reminded(self, user_id: str) -> None:
        await self._call("POST", f"/v1/holdings/deletion-reminders/{user_id}")
