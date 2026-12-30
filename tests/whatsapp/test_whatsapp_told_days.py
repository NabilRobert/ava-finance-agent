"""A frozen reply naming the deletion day counts once it was sent on WhatsApp (bug 269); the
rules both chats share are tested in tests/bot/test_told_days.py."""

from collections.abc import AsyncGenerator
from datetime import date

import pytest

from ava.request.json_types import JsonObject
from ava_client import AvaClient

from ..conftest import Databases
from ..support.days_told import days_told_to
from ..support.plan_chats import PayingPerson
from ..support.unpaid_refusal import UNPAID_REFUSAL
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_plan import PlanTalk
from ..support.whatsapp_talk import talk

DELETED_ON = date(2027, 4, 7)


@pytest.fixture
async def frozen(databases: Databases, monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[PlanTalk]:
    user_id, lid = await connected_person(databases.app)
    refusal: JsonObject = {**UNPAID_REFUSAL, "user_id": str(user_id)}

    async def refuses(*_: object, **__: object) -> JsonObject:
        return refusal

    monkeypatch.setattr(AvaClient, "draft", refuses)
    async with talk(databases.app, is_paying=True) as chat:
        yield PlanTalk(chat, lid, PayingPerson(databases, user_id))


async def test_the_day_counts_once_the_frozen_reply_was_sent(frozen: PlanTalk) -> None:
    await frozen.say("kopi 35rb")
    person = frozen.person
    assert await days_told_to(person.databases, person.payer.user_id) == [DELETED_ON]


async def test_a_reply_whatsapp_never_took_tells_nothing(frozen: PlanTalk) -> None:
    frozen.chat.waha.is_down = True
    assert await frozen.say("kopi 35rb") == []
    person = frozen.person
    assert await days_told_to(person.databases, person.payer.user_id) == []
