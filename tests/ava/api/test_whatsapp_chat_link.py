"""Yosan's WhatsApp chat link: wa.me/<number>, built in one place (ava/whatsapp/connect.py),
for anyone while Yosan has a number (the web's "Chat on WhatsApp", the bot's /help) and for a
signed-in person beside their connection (Account's "Open chat")."""

from collections.abc import AsyncGenerator

import httpx
import pytest

from ava.whatsapp.connect import chat_link

from ...conftest import Databases
from ...support.ava_client import OPERATOR_CONTACT, ava_client, headers
from ...support.whatsapp_people import ready_person

NUMBER = "628000000001"
CHAT = f"https://wa.me/{NUMBER}"


@pytest.fixture
async def ava(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[httpx.AsyncClient]:
    monkeypatch.setenv("AVA_WHATSAPP_NUMBER", NUMBER)
    async with ava_client(databases.app) as client:
        yield client


def test_a_chat_link_with_no_text_opens_an_empty_chat() -> None:
    assert chat_link(NUMBER) == CHAT


def test_a_chat_link_types_its_text_in_encoded() -> None:
    assert chat_link(NUMBER, "Halo Yosan & co") == f"{CHAT}?text=Halo%20Yosan%20%26%20co"


async def test_anyone_may_read_whether_whatsapp_is_on_and_its_chat_link(
    ava: httpx.AsyncClient,
) -> None:
    answer = await ava.get("/v1/whatsapp/chat", headers=headers())
    assert answer.json() == {"is_on": True, "chat_link": CHAT}


async def test_no_chat_link_while_yosan_has_no_whatsapp_number(databases: Databases) -> None:
    async with ava_client(databases.app) as ava:
        answer = await ava.get("/v1/whatsapp/chat", headers=headers())
    assert answer.json() == {"is_on": False, "chat_link": None}


async def test_the_chat_link_route_still_needs_the_caller_key(ava: httpx.AsyncClient) -> None:
    answer = await ava.get("/v1/whatsapp/chat", headers=headers(caller_key=None))
    assert answer.status_code == 401


async def test_a_persons_whatsapp_comes_with_the_chat_link(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await ready_person(databases.app)
    answer = await ava.get(f"/v1/people/{user_id}/whatsapp", headers=headers())
    nothing = {"connected_at": None, "is_only_way_in": False, "is_only_chat": False}
    nothing |= {"is_move_waiting": False, "operator_contact": OPERATOR_CONTACT}
    assert answer.json() == {"is_on": True, "chat_link": CHAT, **nothing}
