"""A plan's code typed on Telegram (D134): what switches the plan on, what each wrong try is
told, and which numbers stay the amounts they are."""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ava.payments.activation import CODE_TRIES_PER_HOUR
from bot.plan_lines import PLAN_LINES, rejected_text

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.payments import add_payer, approved
from ..support.plan_chats import PayingPerson, another_code

EN = PLAN_LINES["en"]
ACTIVE = EN.active.partition("{day}")[0]
ALREADY_ACTIVE = EN.already_active.partition("{day}")[0]


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


@pytest.fixture
async def person(talk: Conversation) -> PayingPerson:
    return PayingPerson(talk.databases, await talk.user_id())


@pytest.mark.parametrize("shape", ["PAKET {}", "paket{}", "plan {}", "{}"])
async def test_their_code_switches_the_plan_on(
    talk: Conversation, person: PayingPerson, shape: str
) -> None:
    code = await person.is_approved()
    await talk.person.say(shape.format(code))
    assert talk.seen()[-1].startswith(ACTIVE)
    assert await person.state() == "active"


async def test_a_code_sent_twice_says_the_plan_is_already_on(
    talk: Conversation, person: PayingPerson
) -> None:
    code = await person.is_approved()
    await talk.person.say(f"PAKET {code}")
    await talk.person.say(f"PAKET {code}")
    assert talk.seen()[-1].startswith(ALREADY_ACTIVE)


async def test_a_code_is_never_the_name_an_amount_waits_for(
    talk: Conversation, person: PayingPerson
) -> None:
    code = await person.is_approved()
    await talk.person.say("25rb")
    await talk.person.say(f"PAKET {code}")
    assert talk.seen()[-1].startswith(ACTIVE)


async def test_a_wrong_code_says_how_to_see_theirs(
    talk: Conversation, person: PayingPerson
) -> None:
    code = await person.is_approved()
    await talk.person.say(f"PAKET {another_code(code)}")
    assert talk.seen()[-1] == EN.wrong_code
    assert await person.state() == "approved"


async def test_someone_elses_code_switches_nothing_on(talk: Conversation) -> None:
    other = await add_payer(talk.databases)
    theirs = (await approved(talk.databases, other, datetime.now(UTC))).code
    await talk.person.say(f"PAKET {theirs}")
    assert talk.seen()[-1] == EN.no_code


async def test_too_many_codes_are_stopped_with_another_way_in(
    talk: Conversation, person: PayingPerson
) -> None:
    code = await person.is_approved()
    for _ in range(CODE_TRIES_PER_HOUR + 1):
        await talk.person.say(f"PAKET {another_code(code)}")
    assert talk.seen()[-1] == EN.too_many_codes.format(web="/web")


async def test_another_number_stays_an_amount_while_a_code_waits(
    talk: Conversation, person: PayingPerson
) -> None:
    number = another_code(await person.is_approved())
    await talk.person.say(number)
    assert talk.seen()[-1].startswith(f"{number} for what?")


async def test_a_parcels_price_stays_an_entry_while_a_code_waits(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.is_approved()
    await talk.person.say("paket 15000")
    assert last_buttons(talk.session)[0].startswith("save:")


async def test_codes_and_payment_words_are_kept_nowhere(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    await talk.person.say("sudah transfer")
    await talk.person.say("paket")
    await talk.person.say("PAKET 12345")
    assert await person.kept_texts() == 0


async def test_while_plans_are_off_the_same_words_are_an_entry(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        await conversation.person.say("PAKET 12345")
        assert last_buttons(conversation.session)[0].startswith("save:")


async def test_someone_not_let_in_is_answered_once(databases: Databases, tmp_path: Path) -> None:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        await conversation.person.say("/start")
        before = len(conversation.seen())
        await conversation.person.say("12345")
        assert len(conversation.seen()) == before + 1


def test_the_admins_words_come_through_as_typed() -> None:
    reason = f"kurang {{cek}} {uuid.uuid4().hex}"
    assert reason in rejected_text("id", reason)
