"""Tips under a saved entry (D152): from the 3rd save, one a day, each at most twice."""

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import delete, func, select, update

from ava.content.tables import ledger_entries, users
from ava.content.tip_tables import chat_tips
from ava.entries import chat_tips as chat_tips_module
from ava.entries.chat_tip_kinds import ChatTip
from ava.entries.chat_tip_uses import tips_in_use
from ava.entries.chat_tips import SavedMoment, may_show_again, tip_after_save
from ava.metadata.tables import requests, steps
from ava.metadata.vocabulary import StepKind
from ava.request.channel import CHANNEL_HEADER

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.entry_json import SavedEntryJson

EVERY_TIP = [str(tip) for tip in ChatTip]
TODAY = date(2026, 12, 29)


async def _draft_id(client: httpx.AsyncClient, user_id: uuid.UUID, channel: str = "") -> str:
    sent = headers() | ({CHANNEL_HEADER: channel} if channel else {})
    body = {"user_id": str(user_id), "text": "kopi 10rb"}
    return (await client.post("/v1/entries/drafts", json=body, headers=sent)).json()["draft_id"]


async def _confirm(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str, **sent: object
) -> SavedEntryJson:
    body = {"user_id": str(user_id), "tips": EVERY_TIP, **sent}
    path = f"/v1/entries/drafts/{draft_id}/confirm"
    return (await client.post(path, json=body, headers=headers())).json()


async def _save(client: httpx.AsyncClient, user_id: uuid.UUID, **sent: object) -> SavedEntryJson:
    return await _confirm(client, user_id, await _draft_id(client, user_id), **sent)


async def _tips_kept(databases: Databases, user_id: uuid.UUID) -> list[str]:
    async with databases.owner.connect() as connection:
        found = await connection.execute(
            select(chat_tips.c.tip).where(chat_tips.c.user_id == user_id)
        )
        return [str(tip) for tip in found.scalars()]


async def _move_tips_back(databases: Databases, user_id: uuid.UUID, days: int) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(chat_tips)
            .where(chat_tips.c.user_id == user_id)
            .values(shown_on=chat_tips.c.shown_on - days)
        )


async def _summary_off(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(summary_enabled=False)
        )


async def test_the_third_save_gets_the_first_tip_and_the_first_two_none(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        first, second, third = [await _save(client, me) for _ in range(3)]
    assert (first["tip"], second["tip"], third["tip"]) == (None, None, "web")
    assert third["status"] == "saved"
    assert await _tips_kept(databases, me) == ["web"]


async def test_a_tip_this_ava_doesnt_know_is_left_out_and_the_entry_saved(
    databases: Databases,
) -> None:
    """Bug 201: a chat newer than Ava offered a tip it didn't know, and the save got a 422."""
    me = await add_person(databases.app)
    offered = ["a_tip_added_later", *EVERY_TIP]
    async with ava_client(databases.app) as client:
        saves = [await _save(client, me, tips=offered) for _ in range(3)]
    assert [saved["status"] for saved in saves] == ["saved"] * 3
    assert saves[2]["tip"] == "web"


async def test_an_evening_save_west_of_utc_is_not_dated_another_day(databases: Databases) -> None:
    """At 23:30 in New York it is already the next day in UTC: the save's day is the
    person's own, so the entry isn't one dated before its save."""
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _save(client, me)
    evening = datetime(2026, 12, 28, 23, 30, tzinfo=ZoneInfo("America/New_York"))
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == me).values(time_zone="America/New_York")
        )
        await connection.execute(
            update(ledger_entries)
            .where(ledger_entries.c.user_id == me)
            .values(saved_at=evening, occurred_on=evening.date())
        )
        in_use = await tips_in_use(connection, me, datetime.now(UTC))
    assert ChatTip.ANOTHER_DAY not in in_use


async def test_one_tip_a_day_then_the_next_one_on_another_day(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        for _ in range(3):
            await _save(client, me)
        same_day = await _save(client, me)
        await _move_tips_back(databases, me, 1)
        next_day = await _save(client, me)
    # The web was shown yesterday, so it waits 30 days; the questions come next.
    assert (same_day["tip"], next_day["tip"]) == (None, "this_month")


@pytest.mark.parametrize(
    ("days_ago", "may_show"),
    [([], True), ([29], False), ([30], True), ([60, 30], False)],
)
def test_a_tip_comes_back_once_after_30_days(days_ago: list[int], may_show: bool) -> None:
    shown = [TODAY - timedelta(days=days) for days in days_ago]
    assert may_show_again(shown, TODAY) is may_show


async def test_the_chat_gets_only_a_tip_it_offered(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        for _ in range(2):
            await _save(client, me)
        offered_one = await _save(client, me, tips=["help"])
        offered_none = await _save(client, me, tips=[])
    assert (offered_one["tip"], offered_none["tip"]) == ("help", None)


async def test_a_changed_save_or_a_waiting_draft_gets_no_tip(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        for _ in range(2):
            await _save(client, me)
        changed = await _save(client, me, amount_minor=12_000)
        waiting = await _draft_id(client, me)
        with_one_waiting = await _save(client, me)
        the_last_one = await _confirm(client, me, waiting)
    assert (changed["tip"], with_one_waiting["tip"], the_last_one["tip"]) == (None, None, "web")


async def test_a_business_entry_gets_no_tip(databases: Databases) -> None:
    moment = SavedMoment(uuid.uuid4(), uuid.uuid4(), False, frozenset(ChatTip))
    async with databases.app.connect() as connection:
        assert await tip_after_save(connection, moment) is None


async def test_what_the_person_already_uses_is_skipped(databases: Databases) -> None:
    me = await add_person(databases.app)
    await _summary_off(databases, me)
    async with ava_client(databases.app) as client:
        await _confirm(client, me, await _draft_id(client, me, "web"))  # used the web
        await _save(client, me)
        await client.post(
            "/v1/questions", json={"user_id": str(me), "question": "bulan ini"}, headers=headers()
        )
        third = await _save(client, me, tips=["web", "this_month", "daily_summary", "help"])
    # Web used, asked a question, summary off: the summary is the first one still useful.
    assert third["tip"] == "daily_summary"


async def test_a_summary_already_on_gets_no_tip_about_it(databases: Databases) -> None:
    me = await add_person(databases.app)  # the daily summary is on for a new person
    async with ava_client(databases.app) as client:
        saves = [await _save(client, me, tips=["daily_summary", "help"]) for _ in range(3)]
    assert saves[2]["tip"] == "help"


async def test_a_web_sign_in_not_told_yet_counts_as_using_the_web(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == me).values(signin_notice_due_at=func.now())
        )
    async with ava_client(databases.app) as client:
        saves = [await _save(client, me) for _ in range(3)]
    assert saves[2]["tip"] == "this_month"


async def test_a_save_still_answers_when_choosing_a_tip_fails(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: object) -> frozenset[ChatTip]:
        raise RuntimeError("a made-up failure")

    monkeypatch.setattr(chat_tips_module, "tips_in_use", broken)
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        saves = [await _save(client, me) for _ in range(3)]
    assert [saved["status"] for saved in saves] == ["saved"] * 3
    assert saves[2]["tip"] is None
    assert await _tips_kept(databases, me) == []


async def test_two_saves_at_the_same_moment_share_one_tip(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        for _ in range(3):
            await _save(client, me)
    await _move_tips_back(databases, me, 1)
    moment = SavedMoment(me, None, False, frozenset({ChatTip.HELP, ChatTip.REPORT}))

    async def one_save() -> ChatTip | None:
        # The owner's login: the save's own connection is scoped to the person already.
        async with databases.owner.begin() as connection:
            return await tip_after_save(connection, moment)

    both = await asyncio.gather(one_save(), one_save())
    assert sorted(str(tip) for tip in both) == ["None", "report"]
    assert caplog.records == []  # the second one simply found today's taken, no failure


async def test_a_save_sent_twice_uses_up_no_second_tip(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        for _ in range(2):
            await _save(client, me)
        draft_id = await _draft_id(client, me)
        await _confirm(client, me, draft_id)
        again = await _confirm(client, me, draft_id)
    assert again["status"] == "draft_not_found"
    assert await _tips_kept(databases, me) == ["web"]


async def test_choosing_a_tip_calls_no_model(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        saves = [await _save(client, me) for _ in range(3)]
    async with databases.owner.connect() as connection:
        generated = await connection.scalar(
            select(func.count())
            .select_from(steps.join(requests, steps.c.request_id == requests.c.request_id))
            .where(requests.c.user_id == me, steps.c.step_kind == StepKind.GENERATE)
        )
    assert (saves[2]["tip"], generated) == ("web", 0)


async def test_the_tips_go_with_the_account(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        for _ in range(3):
            await _save(client, me)
    async with databases.owner.begin() as connection:
        await connection.execute(delete(users).where(users.c.user_id == me))
    assert await _tips_kept(databases, me) == []


async def _asked(client: httpx.AsyncClient, user_id: uuid.UUID, question: str) -> None:
    body = {"user_id": str(user_id), "question": question}
    response = await client.post("/v1/questions", json=body, headers=headers())
    assert response.status_code == 200, response.text


async def test_a_recent_saving_tips_answer_skips_the_saving_tips_tip(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _asked(client, me, "cara hemat")
        saves = [await _save(client, me, tips=["saving_tips", "help"]) for _ in range(3)]
    assert saves[2]["tip"] == "help"


async def test_other_questions_leave_the_saving_tips_tip_offered(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _asked(client, me, "bulan ini")
        tips = ["this_month", "saving_tips", "help"]
        saves = [await _save(client, me, tips=tips) for _ in range(3)]
    assert saves[2]["tip"] == "saving_tips"
