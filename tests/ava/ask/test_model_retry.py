"""One retry and the provider's spend limit (D115), against a fake provider.

A transient error (a rate-limit 429, a 500, 502, 503 or 504) is tried once more within the
answer's deadline; an out-of-credit one (a 402, or a 4xx with a listed credit code) never
is: it gets the `provider_limit` refusal, isn't counted against the person's questions,
and tells the admin at most once an hour, without holding up the reply.
"""

import asyncio
import dataclasses
import json
import threading
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from ava.ask.deadline import Deadline
from ava.ask.model_retry import Attempt, with_one_retry
from ava.ask.provider_alert import ALERT_EVERY_SECONDS, ProviderLimitAlert
from ava.limits.rate_limits import questions_asked_today
from ava.metadata.tables import requests, steps
from ava.metadata.vocabulary import ErrorType
from ava.request.provider_failure import FailureKind, ProviderFailure, failure_kind
from ava.request.recording import StepFailedError

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.fake_provider import ANSWER, Answering, Failing, FakeProvider, Reply
from ...support.scripted_model import services_with

QUESTION = "berapa jajan di Toko Rahasia Kenanga bulan ini?"
SLOW_SEND_SECONDS = 2.0


class RecordedAlerts:
    def __init__(self) -> None:
        self.texts: list[str] = []

    def send(self, text: str) -> None:
        self.texts.append(text)


class SlowAlerts(RecordedAlerts):
    """Telegram taking its time: the send waits until `released`, at most SLOW_SEND_SECONDS."""

    def __init__(self) -> None:
        super().__init__()
        self.released = threading.Event()

    def send(self, text: str) -> None:
        self.released.wait(SLOW_SEND_SECONDS)
        super().send(text)


async def _ask(
    databases: Databases,
    replies: list[Reply],
    alert: ProviderLimitAlert | None = None,
    times: int = 1,
) -> tuple[uuid.UUID, FakeProvider, list[dict[str, object]]]:
    """Asks QUESTION `times` over; the person, the provider, and the last answer's events."""
    user_id = await add_person(databases.app)
    provider = FakeProvider(replies)
    services = dataclasses.replace(services_with(provider.model()), provider_alert=alert)
    events: list[dict[str, object]] = []
    async with ava_client(databases.app, services) as client:
        for _ in range(times):
            body = {"user_id": str(user_id), "question": QUESTION, "channel": "telegram"}
            response = await client.post("/v1/questions", json=body, headers=headers())
            assert response.status_code == 200
            events = [json.loads(line) for line in response.text.splitlines()]
    return user_id, provider, events


async def _generate_steps(databases: Databases) -> list[tuple[int, str]]:
    async with databases.owner.connect() as connection:
        query = (
            select(steps.c.attempt, steps.c.status)
            .where(steps.c.step_kind == "generate")
            .order_by(steps.c.attempt)
        )
        return [(row.attempt, row.status) for row in await connection.execute(query)]


async def _request_outcomes(databases: Databases) -> list[tuple[str, str | None]]:
    async with databases.owner.connect() as connection:
        rows = await connection.execute(select(requests.c.status, requests.c.refusal_reason))
        return [(row.status, row.refusal_reason) for row in rows]


async def test_a_503_is_tried_once_more_and_the_second_answer_is_sent(
    databases: Databases,
) -> None:
    _, provider, events = await _ask(databases, [Failing(503), Answering()])
    assert provider.calls == 2
    streamed = "".join(str(event["text"]) for event in events if event["type"] == "text")
    assert events[-1]["type"] == "done" and ANSWER in streamed
    assert await _generate_steps(databases) == [(1, "failed"), (2, "succeeded")]


@pytest.mark.parametrize(
    "reply", [Failing(429, "rate_limit_exceeded"), Failing(429, "429", type="rate_limit_error")]
)
async def test_a_rate_limit_is_tried_once_more_then_gets_the_usual_failure(
    databases: Databases, reply: Failing
) -> None:
    _, provider, events = await _ask(databases, [reply])
    assert provider.calls == 2  # one retry, never more
    assert events[-1] == {"type": "error", "request_id": events[-1]["request_id"]}
    assert await _request_outcomes(databases) == [("failed", None)]


@pytest.mark.parametrize(
    "reply",
    [
        Failing(402),
        Failing(429, "insufficient_quota"),
        Failing(400, "budget_exceeded"),
        # LiteLLM's proxy, as SumoPod may run it: the money word in "type", the status in
        # "code" (review of D115: it got the generic reply).
        Failing(400, "400", type="budget_exceeded"),
    ],
)
async def test_out_of_credit_is_never_retried_and_gets_its_own_refusal(
    databases: Databases, reply: Failing
) -> None:
    user_id, provider, events = await _ask(databases, [reply, Answering()])
    assert provider.calls == 1
    assert events[-1]["type"] == "error" and events[-1]["reason"] == "provider_limit"
    assert await _request_outcomes(databases) == [("refused", "provider_limit")]
    async with databases.owner.connect() as connection:
        asked = await questions_asked_today(connection, user_id, datetime.now(UTC))
    assert asked == 0  # not the person's doing: not one of their questions for today


async def test_out_of_credit_tells_the_admin_once_with_the_status_only(
    databases: Databases,
) -> None:
    alerts = RecordedAlerts()
    alert = ProviderLimitAlert(alerts)
    await _ask(databases, [Failing(402, "insufficient_quota")], alert, times=3)
    await asyncio.gather(*alert.sending)
    assert len(alerts.texts) == 1
    assert "402" in alerts.texts[0] and "Kenanga" not in alerts.texts[0]


async def test_the_reply_does_not_wait_for_the_admin_alert(databases: Databases) -> None:
    """Review of D115: the alert was sent inside the reply, so a slow Telegram held it."""
    alerts = SlowAlerts()
    alert = ProviderLimitAlert(alerts)
    _, _, events = await _ask(databases, [Failing(402)], alert)
    assert events[-1].get("reason") == "provider_limit"
    assert alerts.texts == []  # the reply came while the alert was still on its way
    alerts.released.set()
    await asyncio.gather(*alert.sending)
    assert len(alerts.texts) == 1


async def test_another_client_error_is_neither_retried_nor_a_provider_limit(
    databases: Databases,
) -> None:
    _, provider, events = await _ask(databases, [Failing(400, "invalid_request_error")])
    assert provider.calls == 1
    assert "reason" not in events[-1]


async def test_the_admin_is_told_again_only_after_an_hour() -> None:
    alerts = RecordedAlerts()
    now = [0.0]
    alert = ProviderLimitAlert(alerts, clock=lambda: now[0])
    alert.tell(402)
    now[0] = ALERT_EVERY_SECONDS - 1
    alert.tell(402)
    now[0] = ALERT_EVERY_SECONDS + 1
    alert.tell(429)
    await asyncio.gather(*alert.sending)
    assert len(alerts.texts) == 2 and any("429" in text for text in alerts.texts)


@pytest.mark.parametrize(
    ("status", "code", "kind"),
    [
        (402, None, "out_of_credit"),
        (429, "insufficient_quota", "out_of_credit"),
        (403, "credit_balance_too_low", "out_of_credit"),
        (400, "budget_exceeded", "out_of_credit"),
        (429, "spend_limit_reached", "out_of_credit"),
        (429, "rate_limit_exceeded", "transient"),
        (429, None, "transient"),
        (500, None, "transient"),
        (502, None, "transient"),
        (503, None, "transient"),
        (504, None, "transient"),
        (400, "invalid_request_error", "other"),
        (403, "permission_denied", "other"),
        # Review of D115: a limit that isn't about money is never out of credit.
        (400, "tokens_limit_reached", "other"),
        (429, "tokens_limit_reached", "transient"),
        (400, "context_length_exceeded", "other"),
        (400, "QUOTA_EXCEEDED", "out_of_credit"),  # codes are matched whatever their case
        (404, None, "other"),
        (501, None, "other"),
    ],
)
def test_a_failure_is_sorted_by_status_and_code(
    status: int, code: str | None, kind: FailureKind
) -> None:
    assert failure_kind(ProviderFailure(status, code)) == kind


def test_a_failure_with_no_provider_answer_is_other() -> None:
    assert failure_kind(None) == "other"


def _failing_then(words: list[str]) -> tuple[list[int], Attempt]:
    """An attempt that fails with a 503 after sending `words`; the tries it was asked for."""
    tries: list[int] = []

    async def attempt(number: int) -> AsyncGenerator[str]:
        tries.append(number)
        for word in words:
            yield word
        raise StepFailedError(ErrorType.MODEL_ERROR, ProviderFailure(503, None))

    return tries, attempt


async def _drain(attempt: Attempt, shown: list[str], seconds: float) -> None:
    async for words in with_one_retry(attempt, shown, Deadline(seconds)):
        shown.append(words)


async def test_no_retry_once_any_of_the_answer_was_shown() -> None:
    tries, attempt = _failing_then(["Kamu "])
    with pytest.raises(StepFailedError):
        await _drain(attempt, [], 30.0)
    assert tries == [1]


async def test_no_retry_when_the_deadline_cannot_fit_one() -> None:
    tries, attempt = _failing_then([])
    with pytest.raises(StepFailedError):
        await _drain(attempt, [], 3.0)
    assert tries == [1]


async def test_a_retry_waits_its_pause_first(monkeypatch: pytest.MonkeyPatch) -> None:
    paused: list[float] = []

    async def pause(seconds: float) -> None:
        paused.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", pause)
    tries, attempt = _failing_then([])
    with pytest.raises(StepFailedError):
        await _drain(attempt, [], 30.0)
    assert tries == [1, 2] and paused == [1.0]
