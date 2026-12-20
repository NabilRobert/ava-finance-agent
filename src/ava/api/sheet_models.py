"""What the Google Sheet routes answer (A6a, D62; the Catatan switch, sheet 2.1): one Pydantic
model per answer, for api/sheet.py, api/sheet_entries.py and api/sheet_manage.py. The bot
reads them through ava_client/sheet.py, which mirrors each model as a TypedDict of the same
name; the web passes them on to the browser as they are (web/routes_sheet.py).

Times are ISO text in UTC, built by the routes as they always were, so Pydantic never
reformats them. A refusal isn't one of these: the routes return it as a JSONResponse.
"""

from typing import Literal

from pydantic import BaseModel

from ava.agreement import Language
from ava.content.sheet_tables import SheetLanguage, SheetStatus, SheetTheme
from ava.sheet.connect import ConnectProblem
from ava.sheet.retry import RetryAnswer


class SheetNoticeResponse(BaseModel):
    """A notice's current version and text: the sheet's own, or the Catatan tabs'."""

    version: int
    language: Language
    text: str


class SheetConnectionResponse(BaseModel):
    """The person's connected sheet, as the web card and `/sheet` show it."""

    status: SheetStatus
    connected_at: str
    written_at: str | None  # None until Yosan first writes the sheet
    # None while Google answers; after a day of failing the card says Yosan keeps trying.
    failing_since: str | None
    lost_reason: str | None  # a SheetsError kind ("not_found", "forbidden"); None unless lost
    link: str  # only in this answer, for the person themselves
    theme: SheetTheme
    language: SheetLanguage


class SheetStateResponse(BaseModel):
    """Where the person is with the sheet: assets, the two switches, and the connection."""

    assets_on: bool
    is_on: bool
    notice_version: int
    entries_on: bool  # the Catatan tabs' own switch (api/sheet_entries.py)
    entries_notice_version: int
    address: str  # Yosan's service account, which the person shares their sheet with
    time_zone: str  # for "Updated 14 Dec 10:32" in the person's own time (D43)
    connection: SheetConnectionResponse | None  # None while no sheet is connected


class SheetSwitchResponse(BaseModel):
    """A switch after a choice, the sheet's own or the Catatan tabs', and the notice now."""

    is_on: bool
    notice_version: int


class SheetCodeResponse(BaseModel):
    """A new A1 code for the sheet, when it stops working and where to share the sheet."""

    code: str
    expires_at: str
    address: str


class SheetCheckResponse(BaseModel):
    """A pasted link checked: connected, or the first problem found. The route leaves unset
    fields out of the JSON, so `problem` comes only with a problem, and `code` and
    `expires_at` only when an expired code was replaced."""

    status: Literal["connected", "problem"]
    problem: ConnectProblem | None = None
    code: str | None = None
    expires_at: str | None = None


class SheetRefreshResponse(BaseModel):
    """Perbarui sekarang went through: the sheet is due now."""

    status: Literal["due"]


class SheetSettingsResponse(BaseModel):
    """The sheet's language and theme after a change."""

    language: SheetLanguage
    theme: SheetTheme


class SheetRetryResponse(BaseModel):
    """Coba lagi's one write: connected, paused, or the problem Google still has. The route
    leaves unset fields out of the JSON, so `problem` comes only with a problem."""

    status: Literal["connected", "paused", "problem"]
    problem: RetryAnswer | None = None  # cant_open, viewer_only or google_busy


class LostSheetResponse(BaseModel):
    """A lost sheet the bot hasn't told the person about yet (src/ava/sheet/notices.py)."""

    user_id: str
    telegram_user_id: int
    language: str | None  # the person's kept language; None until they pick one
    lost_reason: str | None  # a SheetsError kind: "not_found" or "forbidden"
    lost_at: str  # which loss this is: the bot sends it back once told


class LostSheetsResponse(BaseModel):
    """Every loss not told yet, oldest first."""

    sheets: list[LostSheetResponse]


class SheetToldResponse(BaseModel):
    """`told`, or `gone` when the loss was already fixed, replaced or disconnected."""

    status: Literal["told", "gone"]
