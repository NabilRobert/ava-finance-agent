"""The Google Sheets client (src/ava/sheet/google.py): Google's statuses as error kinds, and
one access token reused until it ends. No call leaves the test: httpx's MockTransport
answers, and the key is an RSA key made here."""

import json
from pathlib import Path

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from ava.sheet.google import GoogleSheets, SheetsErrorKind, error_for

GRANT_ADDRESS = "https://oauth2.googleapis.com/token"
GRANTED = "test-access"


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
