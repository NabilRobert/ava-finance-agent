"""The Resend sender (D86) against a fake transport: no email leaves the machine. Each
answer lands as sent, refused (SendingRefused, the code is taken back) or unsure (kept)."""

import json
import logging

import httpx
import pytest

from ava.content.sheet_tables import SheetTheme
from ava.settings import AvaSettings
from ava.signin.email_sender import CodeEmail, SendingRefused
from ava.signin.resend_sender import RESEND_EMAILS_URL, ResendSender, sender_from

EMAIL = CodeEmail("rina@example.com", "482913", 5, "en", SheetTheme.FF4, "a-report-token")
TEST_KEY = "re_test_not_a_real_key"
FROM = "Yosan <masuk@example.com>"
WEB_URL = "https://yosan.example.com"


def _sender(handler: httpx.MockTransport) -> ResendSender:
    return ResendSender(TEST_KEY, FROM, WEB_URL, transport=handler)


def _answering(status: int, body: object | None = None) -> httpx.MockTransport:
    return httpx.MockTransport(lambda _request: httpx.Response(status, json=body or {}))


def _raising(error: type[httpx.TransportError]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error("boom", request=request)

    return httpx.MockTransport(handler)


async def test_a_code_goes_as_one_post_with_the_key_in_text_and_html() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": "email-1"})

    await _sender(httpx.MockTransport(handler)).send_code(EMAIL)
    sent = json.loads(seen[0].content)
    assert [str(request.url) for request in seen] == [RESEND_EMAILS_URL]
    assert seen[0].headers["Authorization"] == f"Bearer {TEST_KEY}"
    assert sent["from"] == FROM
    assert sent["to"] == ["rina@example.com"]
    assert "482913" in sent["subject"]
    assert "5 minutes" in sent["text"]
    assert "482913" in sent["html"]


async def test_the_email_is_in_the_language_the_code_was_asked_in() -> None:
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={})

    await _sender(httpx.MockTransport(handler)).send_code(
        CodeEmail("a@b.co", "1", 5, "id", SheetTheme.FF4, "a-report-token")
    )
    assert "Kode masuk Yosan" in str(seen[0]["subject"])


@pytest.mark.parametrize("status", [400, 422, 429])
async def test_any_refusal_from_resend_is_sending_refused(status: int) -> None:
    with pytest.raises(SendingRefused):
        await _sender(_answering(status, {"name": "daily_quota_exceeded"})).send_code(EMAIL)


async def test_a_refusal_is_logged_by_its_name_never_the_address_or_code(
    caplog: pytest.LogCaptureFixture,
) -> None:
    body = {"name": "rate_limit_exceeded", "message": "rina@example.com 482913"}
    with caplog.at_level(logging.WARNING), pytest.raises(SendingRefused):
        await _sender(_answering(429, body)).send_code(EMAIL)
    assert "rate_limit_exceeded" in caplog.text
    assert "rina@example.com" not in caplog.text
    assert "482913" not in caplog.text


async def test_a_refused_key_says_which_settings_to_check(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.ERROR), pytest.raises(SendingRefused):
        await _sender(_answering(401)).send_code(EMAIL)
    assert "RESEND_API_KEY" in caplog.text


@pytest.mark.parametrize("error", [httpx.ConnectError, httpx.ConnectTimeout])
async def test_no_connection_means_nothing_was_sent(error: type[httpx.TransportError]) -> None:
    with pytest.raises(SendingRefused):
        await _sender(_raising(error)).send_code(EMAIL)


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.RemoteProtocolError])
async def test_no_answer_after_sending_is_unsure_and_raises_nothing(
    error: type[httpx.TransportError],
) -> None:
    await _sender(_raising(error)).send_code(EMAIL)  # the email may have arrived


async def test_a_resend_server_error_is_unsure_and_raises_nothing() -> None:
    await _sender(_answering(500)).send_code(EMAIL)


def test_there_is_no_sender_until_both_settings_are_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AVA_EMAIL_FROM", raising=False)
    monkeypatch.setenv("RESEND_API_KEY", TEST_KEY)
    key_only = AvaSettings(_env_file=None)  # pyright: ignore[reportCallIssue]
    monkeypatch.setenv("AVA_EMAIL_FROM", FROM)
    both = AvaSettings(_env_file=None)  # pyright: ignore[reportCallIssue]
    assert sender_from(key_only) is None
    assert sender_from(both) == ResendSender(TEST_KEY, FROM, both.web_url)
