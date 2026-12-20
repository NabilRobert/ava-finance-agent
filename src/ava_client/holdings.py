"""Holdings through Yosan's API (D51, D54, D55): the opt-in, holding drafts, the worth, and
the person's own kinds (D61).

Kept apart from AvaClient, which is at its size limit; it uses the client's own `call`,
so the caller key and a fresh idempotency key go with every request. Each answer is a
TypedDict mirroring the Pydantic model of the same name in src/ava/api/holding_models.py
(or src/ava/api/assets.py and holding_deletion.py). Where the bot tells a refusal apart, a
method's answer is a union with it, told apart by a key; where the bot asks only once
Yosan lets the person in, it is the answer alone.
"""

from collections.abc import Mapping
from typing import Literal, NotRequired, TypedDict, Unpack

import httpx

from ava_client import AvaClient

ASSETS_OFF = "assets_off"  # Yosan's refusal of any holding request with assets off (D51)


class RefusedResponse(TypedDict):
    """Yosan's refusal: the person isn't let in, assets are off, or a limit is reached."""

    status: Literal["refused"]
    reason: str  # Yosan's RefusalReason, as `assets_off` or `too_many_holdings`
    request_id: NotRequired[str]  # only on a recorded request (a draft or a ✅)


class FailedResponse(TypedDict):
    """A recorded request that broke on Yosan's side."""

    request_id: str
    status: Literal["failed"]
    detail: str


class ProblemResponse(TypedDict):
    """A value Yosan won't keep, or no such draft or kind: `detail` says which."""

    detail: str


class AssetsNoticeResponse(TypedDict):
    """The assets notice's current version and its text (Markdown) in one language."""

    version: int
    language: str
    text: str


class AssetsChoiceResponse(TypedDict):
    """Whether assets are on, and the person's last choice."""

    is_on: bool
    notice_version: int  # the current notice's: switching on must name it
    chosen_at: str | None  # ISO time; None when they never chose
    channel: str | None  # web or bot; None when they never chose


class AssetsChosenResponse(TypedDict):
    """The choice as kept."""

    is_on: bool
    notice_version: int


class HoldingDraftChange(TypedDict, total=False):
    """What to change on a holding draft before ✅; anything left out stays as it is."""

    kind: str
    custom_kind_id: str  # one of the person's own kinds (D61)
    side: str
    name: str
    description: str
    unit: str
    amount_minor: int
    holding_id: str  # which holding an update is for
    purchase_price_minor: int
    purchase_currency: str
    purchase_on: str  # an ISO date
    yearly_rate_bps: int


class HoldingDraftResponse(TypedDict):
    """A holding draft's card: the draft with the person's changes, and what it still needs."""

    status: Literal["draft"]
    draft_id: str
    holding_id: str | None  # the holding an update is for; None for a new one
    side: str
    kind: str | None  # None until the person picks it
    custom_kind_id: str | None  # one of the person's own kinds; None for a fixed kind
    custom_kind_name: str | None
    name: str
    description: str | None
    unit: str
    amount_minor: int | None  # None until typed
    previous_amount_minor: int | None  # an update's amount before it; None for a new one
    on_day: str  # an ISO date
    needs: list[str]  # "kind" and "amount_minor", while missing


class HoldingChoiceResponse(TypedDict):
    """One of several open holdings a message's name matched."""

    holding_id: str
    name: str


class HoldingDraftReadResponse(HoldingDraftResponse):
    """A message read as a holding draft, and the holdings to pick from when several match."""

    request_id: str  # a draft is a recorded request
    which_holding: list[HoldingChoiceResponse]  # empty unless several holdings match


class DraftNotReadResponse(TypedDict):
    """A message that made no draft: a card or account number (nothing is kept), no holding,
    or a message that may be spending or a holding."""

    request_id: str
    status: Literal["sensitive_number", "not_a_holding", "ask_kind"]


class HoldingSavedResponse(TypedDict):
    """✅ saved the draft, as a new holding or a new amount of one."""

    request_id: str
    status: Literal["saved"]
    holding_id: str
    is_update: bool


class HoldingDraftGoneResponse(TypedDict):
    """✅ on a draft already saved or dropped."""

    request_id: str
    status: Literal["gone"]


class HoldingProblemResponse(TypedDict):
    """✅ on a draft Yosan won't keep as it is: `reason` says what it needs."""

    status: Literal["problem"]
    reason: str


class StatusResponse(TypedDict):
    """A change with nothing more to say than that it happened."""

    status: Literal["discarded", "reminded"]


class CustomKindLookResponse(TypedDict):
    """One of the person's own kinds as the worth's breakdown draws it."""

    kind_id: str
    name: str
    side: str
    colour: str
    icon: str


class CustomKindResponse(CustomKindLookResponse):
    """One of the person's own kinds, with how many holdings are of it."""

    holding_count: int


class HoldingKindsResponse(TypedDict):
    """Every kind a holding may take, and the looks a new one of the person's may take."""

    fixed: dict[str, list[str]]  # each side's fixed kinds
    custom: list[CustomKindResponse]  # the person's own, A to Z
    colours: list[str]
    icons: list[str]
    max_custom: int


class KindResponse(TypedDict):
    """A kind just added or changed."""

    kind: CustomKindResponse


class WorthLineResponse(TypedDict):
    """One holding's line in the worth."""

    holding_id: str
    side: str
    kind: str
    name: str
    unit: str
    amount_minor: int  # the holding's own amount, in minor units of its unit
    amount_on: str  # an ISO date
    value: int | None  # in whole home-currency units; None with no price yet
    price: str | None  # per whole unit, a decimal as text; None with no price
    price_at: str | None  # an ISO time; None with no price
    price_source: str | None
    is_estimate: bool
    yearly_rate_bps: int | None
    is_stale: bool
    custom_kind_id: str | None


class WorthResponse(TypedDict):
    """The total and its lines, with every one of the person's own kinds."""

    day: str  # an ISO date
    home_currency: str
    owned: int
    owed: int
    net: int
    excluded: int  # holdings left out for want of a price
    lines: list[WorthLineResponse]
    custom_kinds: list[CustomKindLookResponse]
    price_credit: str


class HoldingDeletionResponse(TypedDict):
    """What deleting would take, and any deletion already asked."""

    count: int
    since: str | None  # an ISO date: when the first was added; None with no holdings
    delete_after: str | None  # an ISO time when a deletion is asked; None otherwise
    would_delete_on: str  # an ISO date: the day it would happen if asked now


class DeletionAskedResponse(TypedDict):
    """Assets are off; the holdings go after `delete_after`."""

    delete_after: str  # an ISO time
    delete_on: str  # an ISO date, where the person is


class DeletionUndoneResponse(TypedDict):
    """Whether a waiting deletion was cancelled."""

    cancelled: bool


class DeletionReminderResponse(TypedDict):
    """One person to remind, the day before their holdings are deleted."""

    user_id: str
    telegram_user_id: int
    language: str | None  # Telegram's language for them; None when it never said
    delete_on: str  # an ISO date, on their own clock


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
    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def _call(
        self,
        method: str,
        path: str,
        body: dict[str, object] | None = None,
        params: dict[str, str] | None = None,
    ) -> httpx.Response:
        return await self._client.call(method, path, body=body, params=params)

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
            "channel": "bot",
        }
        return (await self._call("POST", f"/v1/people/{user_id}/assets", body)).json()

    async def draft(self, user_id: str, text: str) -> DraftAnswer:
        body: dict[str, object] = {"user_id": user_id, "text": text}
        return (await self._call("POST", "/v1/holdings/drafts", body)).json()

    async def change(
        self, user_id: str, draft_id: str, **changes: Unpack[HoldingDraftChange]
    ) -> ChangeAnswer:
        """Changes a holding draft before ✅; it comes back to be confirmed again."""
        body: dict[str, object] = {"user_id": user_id, **changes}
        return (await self._call("PATCH", f"/v1/holdings/drafts/{draft_id}", body)).json()

    async def confirm(self, user_id: str, draft_id: str) -> ConfirmAnswer:
        path = f"/v1/holdings/drafts/{draft_id}/confirm"
        return (await self._call("POST", path, params={"user_id": user_id})).json()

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
        return (await self._call("POST", f"/v1/people/{user_id}/holdings/deletion")).json()

    async def undo_deletion(self, user_id: str) -> bool:
        """True when a waiting deletion was cancelled; False when it already ran."""
        path = f"/v1/people/{user_id}/holdings/deletion"
        undone: DeletionUndoneResponse | RefusedResponse = (await self._call("DELETE", path)).json()
        return bool(undone.get("cancelled"))

    async def due_reminders(self) -> list[DeletionReminderResponse]:
        return (await self._call("GET", "/v1/holdings/deletion-reminders")).json()

    async def reminded(self, user_id: str) -> None:
        await self._call("POST", f"/v1/holdings/deletion-reminders/{user_id}")
