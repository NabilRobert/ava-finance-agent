"""An approval opens an account frozen for not paying at once (D160): WhatsApp says until
which day, once, and asks for no code; someone who asks for the code still gets it."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import httpx
import pytest

from ava_client.payments import PlanPayments
from bot.plan_chat import opened_text
from bot.plan_lines import PLAN_LINES

from ..conftest import Databases
from ..support.plan_chats import PayingPerson
from ..support.plans import move_join_day
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_plan import PlanTalk
from ..support.whatsapp_talk import talk

PAST_THE_FREE_MONTH = datetime(2026, 10, 2, tzinfo=UTC)  # its free month ended 1 November
ID = PLAN_LINES["id"]


@pytest.fixture(params=["whatsapp only", "telegram too"])
async def opened(
    databases: Databases, request: pytest.FixtureRequest
) -> AsyncGenerator[tuple[PlanTalk, str]]:
    """Someone frozen whose payment was just approved, and the code nobody has to send."""
    if request.param == "whatsapp only":
        user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    else:
        user_id, lid = await connected_person(databases.app)
    person = PayingPerson(databases, user_id)
    await move_join_day(databases, user_id, PAST_THE_FREE_MONTH)
    code = await person.is_approved()
    async with talk(databases.app, is_paying=True) as chat:
        yield PlanTalk(chat, lid, person), code


async def _active_again(plan: PlanTalk) -> str:
    last_day = (await plan.person.newest()).last_day
    assert last_day is not None
    return opened_text("id", last_day.isoformat())


@pytest.mark.parametrize(
    "text",
    [
        "sudah bayar",
        "paket",
        "bantuan",
        "perpanjang paketku",
        "cara bayar paket",
        "kapan paketku habis",
    ],
)
async def test_any_reply_says_it_is_active_again_once_and_asks_for_no_code(
    opened: tuple[PlanTalk, str], text: str
) -> None:
    plan, code = opened
    said = await plan.say(text)
    assert said.count(await _active_again(plan)) == 1
    assert ID.approved not in said
    assert code not in "\n".join(said)


async def test_an_entry_is_recorded_again(opened: tuple[PlanTalk, str]) -> None:
    plan, _ = opened
    assert "35.000" in "\n".join(await plan.say("kopi 35rb"))


async def test_asking_for_the_code_still_gives_it(opened: tuple[PlanTalk, str]) -> None:
    plan, code = opened
    assert f"PAKET {code}" in await plan.say("kode paket saya")


async def test_when_the_plan_cannot_be_read_the_code_is_given(
    opened: tuple[PlanTalk, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    plan, code = opened

    async def is_down(*_: object) -> None:
        raise httpx.ConnectError("down")

    monkeypatch.setattr(PlanPayments, "plan", is_down)
    assert f"PAKET {code}" in await plan.say("sudah bayar")
