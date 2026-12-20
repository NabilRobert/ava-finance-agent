"""Yosan's calls to the Google Sheets API (D62): the four it needs, and Google's answers
turned into one error type the connect checks and the queue act on.

Only Yosan's API holds the service account's key (a Compose secret, design section 5). The
key signs a JWT with google-auth's public signer, which is traded for an access token at
Google's token address (the OAuth JWT-bearer grant); the token is kept until a minute
before it ends. Every request goes through httpx, as Yosan's other outside calls do. The
scope is `spreadsheets` and nothing else, so Yosan can open only a sheet whose id it holds.

Values are read unformatted (`UNFORMATTED_VALUE`), so the sheet's locale can't change them,
and nothing read is logged: errors carry Google's status and the failing request's index,
never a cell or a sheet id.

Yosan's own credentials refused (the token grant, or a 401 for the token) is logged as an
error and raised as UNAVAILABLE, not REJECTED: a revoked key or a skewed clock is fixed on
Yosan's side, and every sheet should then carry on, not stay paused.

A key file that is empty, isn't JSON or isn't a service-account key stops start-up with a
MissingSecretError naming the file's path and the setting to fix, never any of its contents.
"""

import json
import logging
import re
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol, cast
from urllib.parse import quote

import httpx
from google.auth import crypt, jwt

from ava.settings import MissingSecretError
from ava.sheet.google_json import Request

SCOPE = "https://www.googleapis.com/auth/spreadsheets"
API = "https://sheets.googleapis.com/v4/spreadsheets"
JWT_BEARER = "urn:ietf:params:oauth:grant-type:jwt-bearer"
TOKEN_LIFETIME_SECONDS = 3600  # Google's most
TOKEN_SPARE_SECONDS = 60  # a new token a minute early, so none ends mid-request
TIMEOUT_SECONDS = 30.0
FAILING_REQUEST = re.compile(r"requests\[(\d+)\]")
NOT_FOUND = 404
UNAUTHORIZED = 401
FORBIDDEN = 403
TOO_MANY_REQUESTS = 429
SERVER_ERROR = 500
# The fields Yosan reads from the key; Google's JSON key always has them.
KEY_FIELDS = ("private_key", "client_email", "token_uri")
KEY_FILE_EMPTY = (
    "GOOGLE_SHEETS_KEY_FILE ({path}) is empty: set GOOGLE_SHEETS_KEY_HOST_FILE to the "
    "service-account JSON key, see docs/deploy.md, Google Sheet"
)
KEY_FILE_NOT_JSON = (
    "GOOGLE_SHEETS_KEY_FILE ({path}) isn't JSON: set GOOGLE_SHEETS_KEY_HOST_FILE to the "
    "service-account JSON key, see docs/deploy.md, Google Sheet"
)
KEY_FILE_NOT_SERVICE_ACCOUNT = (
    "GOOGLE_SHEETS_KEY_FILE ({path}) isn't a service-account key ({problem}): download a new "
    "JSON key for the service account, see docs/deploy.md, Google Sheet"
)

log = logging.getLogger(__name__)


class SheetsErrorKind(StrEnum):
    NOT_FOUND = "not_found"  # 404: deleted, or not shared at all (Google doesn't say which)
    FORBIDDEN = "forbidden"  # 403: shared, but not as Editor; or not shared, on some reads
    BUSY = "busy"  # 429: over the per-minute quota, shared by every sheet
    UNAVAILABLE = "unavailable"  # 5xx, a timeout or no answer: try again later
    REJECTED = "rejected"  # 400 or 401: Yosan's own request is wrong, never tried again


class SheetsError(Exception):
    def __init__(self, kind: SheetsErrorKind, status: int | None, failing_request: int | None):
        super().__init__(f"Google Sheets answered {status or 'nothing'} ({kind})")
        self.kind = kind
        self.status = status
        self.failing_request = failing_request  # the batch's requests[n], for Proses Yosan


@dataclass(frozen=True)
class Tab:
    tab_id: int
    title: str
    index: int


@dataclass(frozen=True)
class Spreadsheet:
    tabs: list[Tab]
    locale: str


class SheetsClient(Protocol):
    """What Yosan needs from Google. Tests use tests/sheet_fakes.py's FakeSheets."""

    @property
    def address(self) -> str:
        """The service account's email, which people share their sheet with."""
        ...

    async def read_spreadsheet(self, sheet_id: str) -> Spreadsheet: ...

    async def read_values(self, sheet_id: str, cell_range: str) -> list[list[object]]: ...

    async def copy_tab(self, from_sheet_id: str, tab_id: int, to_sheet_id: str) -> Tab: ...

    async def batch_update(self, sheet_id: str, requests: list[Request]) -> None: ...


def error_for(status: int, body: str) -> SheetsError:
    """Google's answer as a SheetsError; a 400 names the failing request when Google does."""
    if status == NOT_FOUND:
        return SheetsError(SheetsErrorKind.NOT_FOUND, status, None)
    if status == FORBIDDEN:
        return SheetsError(SheetsErrorKind.FORBIDDEN, status, None)
    if status == TOO_MANY_REQUESTS:
        return SheetsError(SheetsErrorKind.BUSY, status, None)
    if status >= SERVER_ERROR:
        return SheetsError(SheetsErrorKind.UNAVAILABLE, status, None)
    found = FAILING_REQUEST.search(body)
    return SheetsError(SheetsErrorKind.REJECTED, status, int(found[1]) if found else None)


class GoogleSheets:
    """The real client. One per API process; it keeps one access token at a time."""

    def __init__(self, key_file: Path, http: httpx.AsyncClient | None = None) -> None:
        service_account = _service_account_info(key_file)
        self._signer = _signer_for(service_account, key_file)
        self._email: str = service_account["client_email"]
        self._token_url: str = service_account["token_uri"]
        self._http = http or httpx.AsyncClient(timeout=TIMEOUT_SECONDS)
        self._token: str | None = None
        self._token_ends = 0.0

    @property
    def address(self) -> str:
        return self._email

    async def read_spreadsheet(self, sheet_id: str) -> Spreadsheet:
        fields = "properties.locale,sheets.properties(sheetId,title,index)"
        body = await self._call("GET", f"/{sheet_id}", params={"fields": fields})
        tabs = [
            Tab(
                tab["properties"]["sheetId"], tab["properties"]["title"], tab["properties"]["index"]
            )
            for tab in body.get("sheets", [])
        ]
        return Spreadsheet(tabs, body["properties"]["locale"])

    async def read_values(self, sheet_id: str, cell_range: str) -> list[list[object]]:
        params = {"valueRenderOption": "UNFORMATTED_VALUE", "dateTimeRenderOption": "SERIAL_NUMBER"}
        # A tab's name may hold "#" or "?", which would end the path: encode all of it.
        path = f"/{sheet_id}/values/{quote(cell_range, safe='')}"
        body = await self._call("GET", path, params=params)
        return body.get("values", [])

    async def copy_tab(self, from_sheet_id: str, tab_id: int, to_sheet_id: str) -> Tab:
        path = f"/{from_sheet_id}/sheets/{tab_id}:copyTo"
        body = await self._call("POST", path, json={"destinationSpreadsheetId": to_sheet_id})
        return Tab(body["sheetId"], body["title"], body["index"])

    async def batch_update(self, sheet_id: str, requests: list[Request]) -> None:
        await self._call("POST", f"/{sheet_id}:batchUpdate", json={"requests": requests})

    async def _call(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {await self._access_token()}"}
        try:
            answer = await self._http.request(method, API + path, headers=headers, **kwargs)
        except httpx.HTTPError as error:
            raise SheetsError(SheetsErrorKind.UNAVAILABLE, None, None) from error
        if answer.status_code == UNAUTHORIZED:
            self._token = None  # a new one is fetched next time
            raise _credentials_refused(answer.status_code)
        if answer.is_error:
            raise error_for(answer.status_code, answer.text)
        return answer.json()

    async def _access_token(self) -> str:
        if self._token is not None and time.time() < self._token_ends:
            return self._token
        now = int(time.time())
        claims = {
            "iss": self._email,
            "scope": SCOPE,
            "aud": self._token_url,
            "iat": now,
            "exp": now + TOKEN_LIFETIME_SECONDS,
        }
        # google-auth ships no types for jwt.encode either.
        signed: bytes = jwt.encode(self._signer, claims)  # pyright: ignore[reportUnknownMemberType]
        assertion = signed.decode()
        try:
            answer = await self._http.post(
                self._token_url, data={"grant_type": JWT_BEARER, "assertion": assertion}
            )
        except httpx.HTTPError as error:
            raise SheetsError(SheetsErrorKind.UNAVAILABLE, None, None) from error
        if answer.status_code == TOO_MANY_REQUESTS or answer.status_code >= SERVER_ERROR:
            raise error_for(answer.status_code, "")
        if answer.is_error:
            raise _credentials_refused(answer.status_code)
        granted = answer.json()
        self._token = str(granted["access_token"])
        self._token_ends = now + int(granted["expires_in"]) - TOKEN_SPARE_SECONDS
        return self._token


def _credentials_refused(status: int) -> SheetsError:
    log.error(
        "Google refused Yosan's credentials (%s): check the service account key in the "
        "Compose secret and the server's clock; sheets retry until it's fixed",
        status,
    )
    return SheetsError(SheetsErrorKind.UNAVAILABLE, status, None)


def _service_account_info(key_file: Path) -> dict[str, Any]:
    """The key file's JSON, refused with what to fix when it can't be a service-account key."""
    raw = key_file.read_bytes()
    if not raw.strip():
        raise MissingSecretError(KEY_FILE_EMPTY.format(path=key_file))
    service_account = _parse_json(raw)
    if service_account is None:
        raise MissingSecretError(KEY_FILE_NOT_JSON.format(path=key_file))
    if not isinstance(service_account, dict):
        raise _not_a_service_account(key_file, "not a JSON object")
    service_account = cast(dict[str, Any], service_account)
    missing = [field for field in KEY_FIELDS if not isinstance(service_account.get(field), str)]
    if missing:
        raise _not_a_service_account(key_file, "no " + ", no ".join(missing))
    return service_account


def _parse_json(raw: bytes) -> object | None:
    # None rather than raising inside the except: the parser's error keeps the whole text
    # (JSONDecodeError.doc), and a chained error would carry the key into tracebacks.
    try:
        return json.loads(raw)
    except ValueError:  # JSONDecodeError, or UnicodeDecodeError for a binary file
        return None


def _signer_for(service_account: dict[str, Any], key_file: Path) -> object:
    # google-auth ships no types for its signer: kept as an opaque object.
    try:
        return cast(object, crypt.RSASigner.from_service_account_info(service_account))  # pyright: ignore[reportUnknownMemberType]
    except ValueError:
        pass  # raised below, outside the except: google-auth's message can quote the key
    raise _not_a_service_account(key_file, "its private_key can't be read")


def _not_a_service_account(key_file: Path, problem: str) -> MissingSecretError:
    return MissingSecretError(KEY_FILE_NOT_SERVICE_ACCOUNT.format(path=key_file, problem=problem))
