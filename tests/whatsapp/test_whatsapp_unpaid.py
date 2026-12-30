"""WhatsApp for someone frozen for not paying (D160). Ava's
refusal is made up here, so these tests are about what the chat does with it."""

from collections.abc import AsyncGenerator

import pytest

from ava.ask.kind_line import kind_line_text
from ava.request.json_types import JsonObject
from ava_client import AvaClient
from bot.frozen import Frozen, InChat
from bot.plan_lines import PLAN_LINES

from ..conftest import Databases
from ..support.plan_chats import PayingPerson
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_plan import PAID, PlanTalk
from ..support.whatsapp_talk import talk

FROZEN_LINE = Frozen("2027-03-08", "2027-04-07").line(InChat("id", "whatsapp"))
ID = PLAN_LINES["id"]


async def _refuses(*_: object, **__: object) -> JsonObject:
    days: JsonObject = {"frozen_on": "2027-03-08", "deleted_on": "2027-04-07"}
    return {"status": "refused", "reason": "unpaid", **days}


@pytest.fixture
async def frozen(databases: Databases, monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[PlanTalk]:
    user_id, lid = await connected_person(databases.app)
    monkeypatch.setattr(AvaClient, "draft", _refuses)
    async with talk(databases.app, is_paying=True) as chat:
        yield PlanTalk(chat, lid, PayingPerson(databases, user_id))


@pytest.mark.parametrize("text", ["kopi 35rb", "berapa belanja bulan ini?", "halo"])
async def test_an_entry_or_a_question_gets_the_one_frozen_reply(
    frozen: PlanTalk, text: str
) -> None:
    assert await frozen.say(text) == [FROZEN_LINE]


async def test_paying_still_works(frozen: PlanTalk) -> None:
    await frozen.person.signs_up()
    assert await frozen.say("sudah bayar") == [ID.send_photo]
    assert await frozen.photo(PAID) == [ID.proof_kept]
    assert await frozen.say("sudah bayar") == [ID.checking]


@pytest.mark.parametrize("text", ["paket", "perpanjang", "cara bayar paket"])
async def test_the_plan_is_still_answered_for(frozen: PlanTalk, text: str) -> None:
    await frozen.person.can_sign_up()
    said = await frozen.say(text)
    assert said
    assert FROZEN_LINE not in said


@pytest.mark.parametrize(
    "text", ["sudah bayar listrik 200rb", "paket data 50rb", "perpanjang sim 100rb"]
)
async def test_an_entry_with_a_plan_s_word_gets_the_frozen_reply(
    frozen: PlanTalk, text: str
) -> None:
    assert await frozen.say(text) == [FROZEN_LINE]


async def test_someone_in_distress_gets_the_kind_line_first(frozen: PlanTalk) -> None:
    said = await frozen.say("aku mau bunuh diri")
    assert said[0] == kind_line_text("aku mau bunuh diri", "id")
