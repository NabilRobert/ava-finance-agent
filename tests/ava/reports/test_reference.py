"""A report's reference (D97): kept unique in the database, drawn again on a clash, and read
however a person types it."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest

from ava.reports import reference
from ava.reports.reference import file_report, typed_reference
from ava.reports.vocabulary import ReportChannel, ReportKind

from ...conftest import Databases
from ...support.ava_client import add_person

NOW = datetime(2026, 12, 23, 9, tzinfo=UTC)


def _row(user_id: object) -> dict[str, object]:
    return {
        "user_id": user_id,
        "kind": ReportKind.BUG,
        "text": "The chart is blank",
        "channel": ReportChannel.WEB,
        "app_version": "dev",
        "sent_at": NOW,
    }


async def test_a_clashing_reference_is_drawn_again(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    draws: Iterator[str] = iter(["AAAAAA", "AAAAAA", "BBBBBB"])
    monkeypatch.setattr(reference, "new_reference", lambda: next(draws))
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        first = await file_report(connection, _row(user_id))
        second = await file_report(connection, _row(user_id))
    assert (first.reference, second.reference) == ("AAAAAA", "BBBBBB")


def test_a_typed_reference_reads_with_or_without_its_hash_and_case() -> None:
    assert typed_reference(" #3f2a6c ") == typed_reference("3F2A6C") == "3F2A6C"
