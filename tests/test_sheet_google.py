"""The Google Sheets client (src/ava/sheet/google.py): Google's statuses as error kinds, one
access token reused until it ends, and Yosan's own credentials refused without pausing
anyone's sheet. No call leaves the test: httpx's MockTransport answers, and the key is an
RSA key made here."""

import json
import traceback
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

from ava.content.sheet_tables import sheet_connections, sheet_updates
from ava.settings import MissingSecretError
from ava.sheet.google import GoogleSheets, SheetsError, SheetsErrorKind, error_for
from ava.sheet.services import SheetServices
from ava.sheet.update import Outcome, update_sheet
from tests.conftest import Databases
from tests.support.sheet_fakes import FakeSheets
from tests.support.sheet_people import MASTER_KEY, connect_person, note_render

type Answer = Callable[[httpx.Request], httpx.Response]

GRANT_ADDRESS = "https://oauth2.googleapis.com/token"
GRANTED = "test-access"
NOW = datetime(2026, 12, 15, 3, tzinfo=UTC)


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (404, SheetsErrorKind.NOT_FOUND),
        (403, SheetsErrorKind.FORBIDDEN),
        (429, SheetsErrorKind.BUSY),
        (500, SheetsErrorKind.UNAVAILABLE),
        (503, SheetsErrorKind.UNAVAILABLE),
        (400, SheetsErrorKind.REJECTED),
        (401, SheetsErrorKind.REJECTED),
    ],
)
def test_each_google_status_maps_to_its_error_kind(status: int, kind: SheetsErrorKind) -> None:
    assert error_for(status, "").kind == kind


def test_a_rejected_batch_names_the_failing_request() -> None:
    body = '{"error": {"message": "Invalid requests[3].updateCells: bad range"}}'
    assert error_for(400, body).failing_request == 3


def _key_file(folder: Path) -> Path:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    info = {
        "private_key": pem.decode(),
        "private_key_id": "test-key",
        "client_email": "yosan-sheets-test@example.iam.gserviceaccount.com",
        "token_uri": GRANT_ADDRESS,
    }
    path = folder / "key.json"
    path.write_text(json.dumps(info), encoding="utf-8")
    return path


async def test_the_access_token_is_fetched_once_and_reused(tmp_path: Path) -> None:
    token_requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        if str(request.url) == GRANT_ADDRESS:
            token_requests.append(request)
            return httpx.Response(200, json={"access_token": GRANTED, "expires_in": 3600})
        assert request.headers["Authorization"] == f"Bearer {GRANTED}"
        return httpx.Response(200, json={"properties": {"locale": "en_US"}, "sheets": []})

    http = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    sheets = GoogleSheets(_key_file(tmp_path), http)
    await sheets.read_spreadsheet("first-sheet")
    await sheets.read_spreadsheet("second-sheet")
    assert len(token_requests) == 1


async def test_a_tab_named_with_a_hash_or_question_mark_is_read_whole(tmp_path: Path) -> None:
    asked: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        if str(request.url) == GRANT_ADDRESS:
            return httpx.Response(200, json={"access_token": GRANTED, "expires_in": 3600})
        asked.append(request)
        return httpx.Response(200, json={"values": [["7KQ4MX"]]})

    http = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    sheets = GoogleSheets(_key_file(tmp_path), http)
    values = await sheets.read_values("a-sheet", "'Q1 #2?'")
    assert (values, asked[0].url.path) == ([["7KQ4MX"]], "/v4/spreadsheets/a-sheet/values/'Q1 #2?'")


def _google(tmp_path: Path, answer: Answer) -> GoogleSheets:
    return GoogleSheets(
        _key_file(tmp_path), httpx.AsyncClient(transport=httpx.MockTransport(answer))
    )


async def _update_through(databases: Databases, google: GoogleSheets) -> Outcome:
    person = await connect_person(databases.owner, FakeSheets())
    services = SheetServices(google, {}, MASTER_KEY)
    outcome = await update_sheet(databases.app, services, person.user_id, NOW, note_render)
    async with databases.owner.connect() as connection:
        status = await connection.scalar(select(sheet_connections.c.status))
        queued = await connection.scalar(select(sheet_updates.c.last_error))
    assert (status, queued) == ("connected", "unavailable")  # put off, not paused
    return outcome


async def test_a_refused_token_grant_puts_the_sheet_off_and_says_why(
    databases: Databases, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == GRANT_ADDRESS  # nothing reaches the person's sheet
        return httpx.Response(400, json={"error": "invalid_grant"})

    assert await _update_through(databases, _google(tmp_path, answer)) == Outcome.RETRY
    assert "service account key" in caplog.text


async def test_a_refused_access_token_puts_the_sheet_off_and_is_fetched_again(
    databases: Databases, tmp_path: Path
) -> None:
    grants: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        if str(request.url) == GRANT_ADDRESS:
            grants.append(request)
            return httpx.Response(200, json={"access_token": GRANTED, "expires_in": 3600})
        return httpx.Response(401, json={"error": {"status": "UNAUTHENTICATED"}})

    google = _google(tmp_path, answer)
    assert await _update_through(databases, google) == Outcome.RETRY
    with pytest.raises(SheetsError):
        await google.read_spreadsheet("next-sheet")
    assert len(grants) == 2


def _key_refusal(folder: Path, content: str) -> tuple[str, str]:
    """The refusal's message, and everything a traceback of it would print."""
    path = folder / "key.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(MissingSecretError) as refused:
        GoogleSheets(path)
    printed = "".join(traceback.format_exception(refused.value))
    assert str(path) in str(refused.value)
    return str(refused.value), printed


def test_an_empty_key_file_says_which_setting_to_fix(tmp_path: Path) -> None:
    message, _ = _key_refusal(tmp_path, "")
    assert "is empty" in message
    assert "GOOGLE_SHEETS_KEY_HOST_FILE" in message


def test_a_key_file_that_isnt_json_says_so_without_quoting_it(tmp_path: Path) -> None:
    content = "not-json-SECRET-7KQ4MX"
    message, printed = _key_refusal(tmp_path, content)
    assert "isn't JSON" in message
    assert "SECRET" not in printed


def test_a_key_without_a_private_key_names_the_missing_field(tmp_path: Path) -> None:
    info = {"client_email": "SECRET@example.iam.gserviceaccount.com", "token_uri": GRANT_ADDRESS}
    message, printed = _key_refusal(tmp_path, json.dumps(info))
    assert "no private_key" in message
    assert "SECRET" not in printed


def test_an_unreadable_private_key_is_refused_without_quoting_it(tmp_path: Path) -> None:
    info = {
        "private_key": "-----BEGIN PRIVATE KEY-----\nSECRET\n-----END PRIVATE KEY-----\n",
        "client_email": "yosan-sheets-test@example.iam.gserviceaccount.com",
        "token_uri": GRANT_ADDRESS,
    }
    message, printed = _key_refusal(tmp_path, json.dumps(info))
    assert "private_key can't be read" in message
    assert "SECRET" not in printed
