"""People's own categories on Telegram (D60), as scripted conversations: ➕ in a draft's 🏷️
list makes one from the next message and files the draft under it; it's offered in 🏷️
after that; and a name that exists files the draft there instead of making a second, unless
it's a category of the other side (spending or income)."""

from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from ava.content.category_tables import custom_categories
from ava.content.tables import ledger_entries
from ava_client import AvaClient
from bot.category_lines import EN
from bot.own_categories import MENDED_BY_ANOTHER_NAME, made_or_existing
from bot.replies import lines_for

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def _new_category_for(talk: Conversation, text: str, name: str) -> None:
    """A draft, then 🏷️ → ➕ → the name."""
    await talk.person.say(text)
    await talk.person.tap(_button(talk, "cats:"))
    await talk.person.tap(_button(talk, "ncat:"))
    await talk.person.say(name)


async def _names(talk: Conversation) -> list[str]:
    async with talk.databases.owner.connect() as connection:
        return list((await connection.scalars(select(custom_categories.c.name))).all())


async def test_plus_makes_a_category_from_the_next_message_and_files_the_draft(
    talk: Conversation,
) -> None:
    await _new_category_for(talk, "kopi 35rb", "ngopi")
    said, card = talk.seen()[-2:]
    assert said == EN.made.format(name="Ngopi")
    assert "Ngopi" in card
    assert await _names(talk) == ["Ngopi"]


async def test_a_made_category_is_offered_in_the_next_draft_s_list(talk: Conversation) -> None:
    await _new_category_for(talk, "kopi 35rb", "ngopi")
    await talk.person.say("teh 10rb")
    await talk.person.tap(_button(talk, "cats:"))
    offered = last_buttons(talk.session)
    await talk.person.tap(_button(talk, "ocat:"))
    assert offered[-3].startswith("cat:") and offered[-3].endswith(":Lainnya")  # last, still
    assert "Ngopi" in talk.seen()[-1]


async def test_a_name_that_exists_files_the_draft_there(talk: Conversation) -> None:
    await _new_category_for(talk, "kopi 35rb", "makan")
    said, card = talk.seen()[-2:]
    assert said == EN.filed_existing.format(name="Makan")
    assert "Makan" in card
    assert await _names(talk) == []


async def test_a_spending_category_s_name_for_income_says_so_and_keeps_the_draft(
    talk: Conversation,
) -> None:
    await talk.person.say("gaji 5jt")
    save = _button(talk, "save:")
    await talk.person.tap(_button(talk, "cats:"))
    await talk.person.tap(_button(talk, "ncat:"))
    await talk.person.say("Makan")  # a built-in, but for spending
    said = talk.seen()[-1]
    await talk.person.tap(save)  # the draft is still there: ✅ on its card saves it
    assert said == EN.other_side
    assert await talk.count(ledger_entries) == 1


async def test_a_forged_own_category_button_with_a_negative_place_files_nothing(
    talk: Conversation,
) -> None:
    await _new_category_for(talk, "kopi 35rb", "jajan")
    await talk.person.say("teh 10rb")
    save = _button(talk, "save:")
    await talk.person.tap(_button(talk, "cats:"))
    own = _button(talk, "ocat:")
    await talk.person.tap(own.rsplit(":", 1)[0] + ":-1")  # would count from the end
    await talk.person.tap(save)
    async with talk.databases.owner.connect() as connection:
        category = await connection.scalar(
            select(ledger_entries.c.category).where(ledger_entries.c.transaction_name == "teh")
        )
    assert category != "Jajan"


async def test_a_full_list_of_categories_says_so(
    talk: Conversation, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Yosan runs in-process
    monkeypatch.setattr("ava.entries.custom_categories.MAX_CUSTOM_CATEGORIES", 1)
    await _new_category_for(talk, "kopi 35rb", "kopi susu")
    await _new_category_for(talk, "teh 10rb", "teh tarik")
    assert talk.seen()[-1] == EN.too_many
    assert await _names(talk) == ["Kopi Susu"]


async def test_every_category_button_fits_telegram_s_limit(talk: Conversation) -> None:
    await _new_category_for(talk, "kopi 35rb", "x" * 40)
    await talk.person.say("teh 10rb")
    await talk.person.tap(_button(talk, "cats:"))
    assert max(len(data.encode()) for data in last_buttons(talk.session)) <= 64


async def test_a_name_with_a_card_number_says_so_and_waits_for_another(
    talk: Conversation,
) -> None:
    await _new_category_for(talk, "kopi 35rb", "kartu 4111111111111111")
    said = talk.seen()[-1]
    await talk.person.say("ngopi")
    assert (said, await _names(talk)) == (lines_for(None).sensitive, ["Ngopi"])


async def _refusal_for(detail: str) -> object:
    """What made_or_existing answers when Ava refuses a new category with this detail."""

    async def refuse(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(409, json={"detail": detail})

    transport = httpx.MockTransport(refuse)
    async with httpx.AsyncClient(transport=transport, base_url="http://ava") as http:
        return await made_or_existing(
            AvaClient(http, "key", "telegram"), "person", "Kopi", "spending"
        )


async def test_a_refusal_ava_names_is_kept_as_that_reason() -> None:
    assert await _refusal_for("too_many") == "too_many"
    assert await _refusal_for("sensitive_number") == "sensitive_number"


async def test_a_refusal_the_bot_does_not_know_is_not_known_and_not_waited_on() -> None:
    reason = await _refusal_for("unknown_icon")
    assert reason == "not_known"
    assert reason not in MENDED_BY_ANOTHER_NAME  # told as a bad name, then the wait ends
