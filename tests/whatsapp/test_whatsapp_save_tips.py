"""Tips under a saved entry on WhatsApp (D152): inside the saved card's own message, in
WhatsApp's own words, and left out when the reply already brings other news."""

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select, update

from ava.content.tables import ledger_entries, users
from ava_client.whatsapp import WhatsApp
from bot import replies
from whatsapp.context import voice_for
from whatsapp.save_tips import TipText, whatsapp_tip, with_tip_placed

from ..conftest import Databases
from ..support.whatsapp_people import connected_person, spent_on
from ..support.whatsapp_talk import talk

WEB_TIP = "Tahukah kamu? Kirim “web” untuk membuka dasbormu."


async def test_the_third_ya_gets_the_tip_in_the_same_message(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        for amount in ("10rb", "20rb"):
            await chat.say(lid, f"kopi {amount}")
            await chat.say(lid, "ya")
        await chat.say(lid, "kopi 30rb")
        third = await chat.say(lid, "ya")
    assert len(third) == 1
    assert third[0].endswith(f"\n\n{WEB_TIP}")


async def _night_passes(databases: Databases, user_id: uuid.UUID) -> None:
    """Yesterday's summary not sent yet, as on a new morning."""
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(summary_sent_for=None)
        )


async def test_a_morning_summary_on_the_save_leaves_the_tip_for_the_next_save(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 10rb")  # left open overnight
        yesterday = datetime.now(UTC).date() - timedelta(days=1)
        for _ in range(2):
            await spent_on(databases.owner, user_id, yesterday)
        await _night_passes(databases, user_id)
        morning = await chat.say(lid, "ya")  # the day's first message: the summary comes
        await chat.say(lid, "kopi 20rb")
        later = await chat.say(lid, "ya")
    assert replies.LINES["id"].summary_yesterday in morning[0]
    assert not any(WEB_TIP in text for text in morning)
    assert later[-1].endswith(f"\n\n{WEB_TIP}")


def _failing_once[**P, T](
    real: Callable[P, Awaitable[T]], failures: list[str]
) -> Callable[P, Awaitable[T]]:
    """The call, failing as a lost connection the first time after `failures` gets "on"."""

    async def call(*args: P.args, **kwargs: P.kwargs) -> T:
        if failures == ["on"]:
            failures.append("failed")
            raise httpx.ConnectError("Ava blipped")
        return await real(*args, **kwargs)

    return call


async def _saved_entries(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        count = await connection.scalar(select(func.count()).select_from(ledger_entries))
    return count or 0


@pytest.mark.parametrize("lookup", ["first_summary", "notices"])
async def test_a_failed_news_lookup_still_saves_without_a_tip(
    databases: Databases,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    lookup: str,
) -> None:
    failures: list[str] = []
    monkeypatch.setattr(WhatsApp, lookup, _failing_once(getattr(WhatsApp, lookup), failures))
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        for amount in ("10rb", "20rb", "30rb"):
            await chat.say(lid, f"kopi {amount}")
            failures[:] = ["on"] if amount == "30rb" else []  # just before the third "ya"
            third = await chat.say(lid, "ya")
        await chat.say(lid, "kopi 40rb")
        fourth = await chat.say(lid, "ya")
    assert failures == ["on", "failed"]
    assert "whatsapp_tip_lookup_failed error_type=ConnectError" in caplog.text
    assert await _saved_entries(databases) == 4
    assert not any(WEB_TIP in text for text in third)
    assert fourth[-1].endswith(f"\n\n{WEB_TIP}")  # not counted as shown: the next save has it


def test_whatsapp_names_its_own_word_in_each_language() -> None:
    assert whatsapp_tip("web", voice_for("id")) == [WEB_TIP]
    [english] = whatsapp_tip("help", voice_for("en"))
    assert english == "Did you know? See everything Yosan can do: send “help”."
    assert whatsapp_tip("a_tip_from_a_newer_ava", voice_for("ja")) == []


def test_a_tip_joins_the_card_above_it() -> None:
    placed = with_tip_placed(["card", TipText("tip")], has_other_news=False)
    assert placed == ["card\n\ntip"]


def test_a_tip_is_dropped_when_the_reply_brings_other_news() -> None:
    assert with_tip_placed(["card", TipText("tip")], has_other_news=True) == ["card"]
    assert with_tip_placed([TipText("tip")], has_other_news=False) == []
