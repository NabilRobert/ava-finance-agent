"""Ava's reminder loop (src/ava/plans/reminder_loop.py, D137, D138): a failed round of
reminders or emails is logged and the loop goes on; with plans off there is no loop."""

import asyncio
import logging
from datetime import UTC, date, datetime

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from ava.plans.reminder_loop import reminders_running, send_emails_now, write_reminders_now
from ava.signin.email_sender import FakeEmailSender

# Nothing listens on port 1, so every connection fails at once.
UNREACHABLE = "postgresql+asyncpg://nobody@127.0.0.1:1/nothing"
STARTS_ON = date(2027, 2, 1)


async def test_a_failed_round_is_logged_not_raised(caplog: pytest.LogCaptureFixture) -> None:
    engine = create_async_engine(UNREACHABLE)
    try:
        with caplog.at_level(logging.ERROR, logger="ava.plans.reminder_loop"):
            await write_reminders_now(engine, STARTS_ON, datetime.now(UTC))
    finally:
        await engine.dispose()
    assert "writing the plan reminders failed" in caplog.text


async def test_a_failed_email_round_is_logged_not_raised(
    caplog: pytest.LogCaptureFixture,
) -> None:
    engine = create_async_engine(UNREACHABLE)
    try:
        with caplog.at_level(logging.ERROR, logger="ava.plans.reminder_loop"):
            await send_emails_now(engine, FakeEmailSender(), STARTS_ON, datetime.now(UTC))
    finally:
        await engine.dispose()
    assert "sending the plan emails failed" in caplog.text


async def test_no_loop_runs_while_plans_are_off() -> None:
    engine = create_async_engine(UNREACHABLE)
    before = len(asyncio.all_tasks())
    async with reminders_running(engine, None, None, is_deletion_on=False):
        running = len(asyncio.all_tasks())
    await engine.dispose()
    assert running == before
