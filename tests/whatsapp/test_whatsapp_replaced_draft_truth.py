"""The replaced-draft line only when Ava says the older draft is still unsaved (D116). The
web shows WhatsApp's drafts too and can save or turn them down, which the chat's memory never
hears of; and when Ava can't say in time, the reply goes without the line. All data made up.
"""

import asyncio
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final, cast

import httpx
import pytest
from sqlalchemy import delete, select

from ava.content.tables import entry_drafts
from ava_client.whatsapp import DraftOutcome, WhatsApp
from whatsapp import replaced_draft
from whatsapp.chat_state import ChatState, OpenDraft
from whatsapp.context import ChatContext, voice_for
from whatsapp.drafts import shown_new_draft
from whatsapp.lines import ID
from whatsapp.name_wait import Sent

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import Talk, talk

# What takes the older card's place: a new card, or a bare amount's name question (D112).
SECOND_ENTRIES: Final = ["nasi 20rb", "30000"]
LINE_START: Final = ID.draft_replaced.partition("{draft}")[0]
KOPI_LINE: Final = ID.draft_replaced.format(draft="kopi · Rp35.000")
SLOW_SECONDS: Final = 1.0  # longer than the shortened lookup time below
SHORT_LOOKUP_SECONDS: Final = 0.05

type Fault = Callable[[pytest.MonkeyPatch], None]


def _is_plain_reply(reply: str, second: str) -> bool:
    """The second entry's own card or name question, with no replaced-draft line."""
    return not reply.startswith(LINE_START) and second.split()[0] in reply


async def _only_draft_id(databases: Databases) -> uuid.UUID:
    async with databases.owner.connect() as connection:
        return (await connection.scalars(select(entry_drafts.c.draft_id))).one()


async def _save_on_web(chat: Talk, user_id: uuid.UUID, draft_id: uuid.UUID) -> None:
    path = f"/v1/entries/drafts/{draft_id}/confirm"
    saved = await chat.ava.post(path, json={"user_id": str(user_id)}, headers=headers())
    assert saved.status_code == 200, saved.text


async def _turn_down_on_web(chat: Talk, user_id: uuid.UUID, draft_id: uuid.UUID) -> None:
    path, params = f"/v1/entries/drafts/{draft_id}", {"user_id": str(user_id)}
    dropped = await chat.ava.delete(path, params=params, headers=headers())
    assert dropped.status_code == 200, dropped.text


@pytest.mark.parametrize("second", SECOND_ENTRIES)
async def test_a_draft_saved_on_the_web_is_never_called_unsaved(
    databases: Databases, second: str
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await _save_on_web(chat, user_id, await _only_draft_id(databases))
        [reply] = await chat.say(lid, second)
    assert _is_plain_reply(reply, second)


@pytest.mark.parametrize("second", SECOND_ENTRIES)
async def test_a_draft_turned_down_on_the_web_is_never_called_unsaved(
    databases: Databases, second: str
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await _turn_down_on_web(chat, user_id, await _only_draft_id(databases))
        [reply] = await chat.say(lid, second)
    assert _is_plain_reply(reply, second)


@pytest.mark.parametrize("second", SECOND_ENTRIES)
async def test_a_draft_that_ran_out_is_still_called_unsaved(
    databases: Databases, second: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        async with databases.owner.begin() as connection:
            await connection.execute(delete(entry_drafts))  # as the sweep does when it runs out
        [reply] = await chat.say(lid, second)
    assert reply.startswith(KOPI_LINE + "\n\n")


def _ava_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    async def failing(_self: WhatsApp, _user_id: str, _draft_id: str) -> DraftOutcome | None:
        raise httpx.ConnectError("Ava blipped")

    monkeypatch.setattr(WhatsApp, "draft_outcome", failing)


def _ava_is_slow(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ava would say "still unsaved", but too late to be waited for."""

    async def slow(_self: WhatsApp, _user_id: str, _draft_id: str) -> DraftOutcome | None:
        await asyncio.sleep(SLOW_SECONDS)
        return None

    monkeypatch.setattr(replaced_draft, "LOOKUP_SECONDS", SHORT_LOOKUP_SECONDS)
    monkeypatch.setattr(WhatsApp, "draft_outcome", slow)


@pytest.mark.parametrize("fault", [_ava_fails, _ava_is_slow])
@pytest.mark.parametrize("second", SECOND_ENTRIES)
async def test_when_ava_cannot_say_in_time_the_reply_goes_without_the_line(
    databases: Databases, monkeypatch: pytest.MonkeyPatch, fault: Fault, second: str
) -> None:
    fault(monkeypatch)
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        [reply] = await chat.say(lid, second)
    assert _is_plain_reply(reply, second)


async def test_only_a_replaced_draft_makes_whatsapp_ask_ava(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []
    real = WhatsApp.draft_outcome

    async def counted(self: WhatsApp, user_id: str, draft_id: str) -> DraftOutcome | None:
        asked.append(draft_id)
        return await real(self, user_id, draft_id)

    monkeypatch.setattr(WhatsApp, "draft_outcome", counted)
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        asked_after_first = len(asked)
        await chat.say(lid, "nasi 20rb")
    assert (asked_after_first, len(asked)) == (0, 1)


@dataclass
class RecordedOutcomes:
    """Ava's answer for any draft: still unsaved. Keeps which drafts were asked about."""

    asked: list[str] = field(default_factory=list[str])

    async def draft_outcome(self, _user_id: str, draft_id: str) -> DraftOutcome | None:
        self.asked.append(draft_id)
        return None


@dataclass
class StateOnly:
    state: ChatState = field(default_factory=ChatState)
    whatsapp: RecordedOutcomes = field(default_factory=RecordedOutcomes)


async def test_a_cancelled_name_wait_leaves_the_card_open_and_names_nothing() -> None:
    """Only a new name question takes the open card; any other answer about a wait leaves
    it open, so it was replaced by nothing and Ava isn't asked."""
    held = StateOnly()
    held.state.keep_draft("person", OpenDraft("draft-1", "kopi", name="kopi", amount_minor=35000))
    voice = voice_for("id")
    context = cast(ChatContext, held)  # the chat state and the outcome read are all it uses
    heard = await shown_new_draft(context, "person", {"status": "name_cancelled"}, voice, Sent())
    assert heard == [voice.bot.name_wait_cancelled]
    assert held.whatsapp.asked == []
