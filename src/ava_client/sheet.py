"""The Google Sheet through Yosan's API (A6a, D62): its opt-in, connecting a sheet, the buttons
on a connected one (the Catatan tabs' switch among them, sheet 2.1), and the losses the bot
tells once.

Kept apart from AvaClient, like Holdings; it uses the client's own `call`, so the caller key
and a fresh idempotency key go with every request. Yosan's answers come back as they are,
with the HTTP status beside them: the bot reads `status`, `problem` and `detail` from them.
Each `…Response` mirrors the Pydantic model of the same name in `ava/api/sheet_models.py`.
"""

from typing import Literal, NotRequired, TypedDict

import httpx

from ava_client import AvaClient
from ava_client.holdings import ChoiceChannel

# The words Ava's sheet enums send (ava.content.sheet_tables, ava.sheet.connect and
# ava.sheet.retry), and the languages a notice comes in.
type SheetStatus = Literal["connected", "lost", "paused"]
type SheetTheme = Literal["mot", "dun", "ddo", "ff4"]
type SheetLanguage = Literal["id", "en", "ja"]
type ConnectProblem = Literal[
    "not_a_sheets_link",
    "cant_open",
    "wrong_code",
    "not_empty",
    "viewer_only",
    "code_expired",
    "google_busy",
    "too_many_tries",
]
type RetryProblem = Literal["cant_open", "viewer_only", "google_busy"]


class SheetNoticeResponse(TypedDict):
    """A notice's current version and text: the sheet's own, or the Catatan tabs'."""

    version: int
    language: SheetLanguage
    text: str


class SheetConnectionResponse(TypedDict):
    """The person's connected sheet, as the web card and `/sheet` show it."""

    status: SheetStatus
    connected_at: str
    written_at: str | None  # None until Yosan first writes the sheet
    # None while Google answers; after a day of failing the card says Yosan keeps trying.
    failing_since: str | None
    lost_reason: str | None  # a SheetsError kind ("not_found", "forbidden"); None unless lost
    link: str
    theme: SheetTheme
    language: SheetLanguage


class SheetStateResponse(TypedDict):
    """Where the person is with the sheet: assets, the two switches, and the connection."""

    assets_on: bool
    is_on: bool
    notice_version: int
    entries_on: bool  # the Catatan tabs' own switch
    entries_notice_version: int
    address: str  # Yosan's service account, which the person shares their sheet with
    time_zone: str
    connection: SheetConnectionResponse | None  # None while no sheet is connected


class SheetSwitchResponse(TypedDict):
    """A switch after a choice, the sheet's own or the Catatan tabs', and the notice now."""

    is_on: bool
    notice_version: int


class SheetCodeResponse(TypedDict):
    """A new A1 code for the sheet, when it stops working and where to share the sheet."""

    code: str
    expires_at: str
    address: str


class SheetCheckResponse(TypedDict):
    """A pasted link checked: connected, or the first problem found."""

    status: Literal["connected", "problem"]
    problem: NotRequired[ConnectProblem]  # only with "problem"
    code: NotRequired[str]  # only when an expired code was replaced, with expires_at
    expires_at: NotRequired[str]


class SheetRefreshResponse(TypedDict):
    """Perbarui sekarang went through: the sheet is due now."""

    status: Literal["due"]


class SheetSettingsResponse(TypedDict):
    """The sheet's language and theme after a change."""

    language: SheetLanguage
    theme: SheetTheme


class SheetRetryResponse(TypedDict):
    """Coba lagi's one write: connected, paused, or the problem Google still has."""

    status: Literal["connected", "paused", "problem"]
    problem: NotRequired[RetryProblem]  # only with "problem"


class LostSheetResponse(TypedDict):
    """A lost sheet the bot hasn't told the person about yet."""

    user_id: str
    telegram_user_id: int
    language: str | None  # the person's kept language; None until they pick one
    lost_reason: str | None  # a SheetsError kind: "not_found" or "forbidden"
    lost_at: str  # which loss this is: sent back once told


class LostSheetsResponse(TypedDict):
    """Every loss not told yet, oldest first."""

    sheets: list[LostSheetResponse]


class Answered(TypedDict):
    """What `Sheet` adds to each answer: the HTTP status, beside a refusal's own fields.

    Read `http_status` first: on a refusal Yosan's JSON is the refusal, `{"detail": ...}` or
    `{"status": "refused", "reason": ...}`, and the answer's own fields are missing."""

    http_status: int
    detail: NotRequired[str]  # a refusal's words: what's in the way
    reason: NotRequired[str]  # a gate's refusal code, such as "assets_off" or "rate_limited"


class SheetNoticeAnswer(SheetNoticeResponse, Answered):
    """A notice, with the HTTP status."""


class SheetStateAnswer(SheetStateResponse, Answered):
    """The person's sheet, with the HTTP status."""


class SheetSwitchAnswer(SheetSwitchResponse, Answered):
    """A switch, with the HTTP status."""


class SheetCodeAnswer(SheetCodeResponse, Answered):
    """A new code, with the HTTP status."""


class SheetCheckAnswer(SheetCheckResponse, Answered):
    """A checked link, with the HTTP status."""


class SheetRefreshAnswer(SheetRefreshResponse, Answered):
    """Perbarui sekarang, with the HTTP status."""


class SheetSettingsAnswer(SheetSettingsResponse, Answered):
    """The sheet's language and theme, with the HTTP status."""


class SheetRetryAnswer(SheetRetryResponse, Answered):
    """Coba lagi, with the HTTP status."""


class LostSheetsAnswer(LostSheetsResponse, Answered):
    """The losses not told yet, with the HTTP status."""


def _with_status[AnswerT: Answered](answer: AnswerT, http_status: int) -> AnswerT:
    """Yosan's parsed JSON, typed as the method's answer, with the HTTP status added."""
    answer["http_status"] = http_status
    return answer


class Sheet:
    """`channel` is the chat a switch is recorded as coming from."""

    def __init__(self, client: AvaClient, channel: ChoiceChannel = "bot") -> None:
        self._client = client
        self._channel: ChoiceChannel = channel

    async def _call(
        self,
        method: str,
        path: str,
        body: dict[str, object] | None = None,
        params: dict[str, str] | None = None,
    ) -> httpx.Response:
        return await self._client.call(method, path, body=body, params=params)

    async def notice(self, language: str) -> SheetNoticeAnswer:
        response = await self._call("GET", "/v1/sheet/notice", params={"language": language})
        return _with_status(response.json(), response.status_code)

    async def state(self, user_id: str) -> SheetStateAnswer:
        """Assets on, the sheet agreed, Yosan's address and the connection (or None)."""
        response = await self._call("GET", f"/v1/people/{user_id}/sheet")
        return _with_status(response.json(), response.status_code)

    async def switch(self, user_id: str, is_on: bool, notice_version: int) -> SheetSwitchAnswer:
        body: dict[str, object] = {
            "is_on": is_on,
            "notice_version": notice_version,
            "channel": self._channel,
        }
        response = await self._call("POST", f"/v1/people/{user_id}/sheet/choice", body)
        return _with_status(response.json(), response.status_code)

    async def entries_notice(self, language: str) -> SheetNoticeAnswer:
        params = {"language": language}
        response = await self._call("GET", "/v1/sheet/entries-notice", params=params)
        return _with_status(response.json(), response.status_code)

    async def switch_entries(
        self, user_id: str, is_on: bool, notice_version: int
    ) -> SheetSwitchAnswer:
        """The Catatan and Per bulan tabs on (under the notice shown) or off."""
        body: dict[str, object] = {
            "is_on": is_on,
            "notice_version": notice_version,
            "channel": self._channel,
        }
        response = await self._call("POST", f"/v1/people/{user_id}/sheet/entries", body)
        return _with_status(response.json(), response.status_code)

    async def new_code(self, user_id: str) -> SheetCodeAnswer:
        response = await self._call("POST", f"/v1/people/{user_id}/sheet/code")
        return _with_status(response.json(), response.status_code)

    async def check(self, user_id: str, link: str) -> SheetCheckAnswer:
        """A Telegram connect: no theme (FF4) and the person's own language."""
        response = await self._call("POST", f"/v1/people/{user_id}/sheet/check", {"link": link})
        return _with_status(response.json(), response.status_code)

    async def refresh(self, user_id: str) -> SheetRefreshAnswer:
        response = await self._call("POST", f"/v1/people/{user_id}/sheet/refresh")
        return _with_status(response.json(), response.status_code)

    async def set_language(self, user_id: str, language: str) -> SheetSettingsAnswer:
        body: dict[str, object] = {"language": language}
        response = await self._call("PATCH", f"/v1/people/{user_id}/sheet", body)
        return _with_status(response.json(), response.status_code)

    async def retry(self, user_id: str) -> SheetRetryAnswer:
        response = await self._call("POST", f"/v1/people/{user_id}/sheet/retry")
        return _with_status(response.json(), response.status_code)

    async def lost(self) -> list[LostSheetResponse]:
        """Every lost sheet not yet told, with the person's Telegram id and language."""
        response = await self._call("GET", "/v1/sheet/lost")
        answer: LostSheetsAnswer = _with_status(response.json(), response.status_code)
        return answer["sheets"]

    async def told(self, user_id: str, lost_at: str) -> None:
        body: dict[str, object] = {"lost_at": lost_at}
        response = await self._call("POST", f"/v1/people/{user_id}/sheet/lost-told", body)
        response.json()  # read though unused, so an answer that isn't JSON still raises
