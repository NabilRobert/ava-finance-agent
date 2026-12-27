""" "web" on WhatsApp gives anyone let in the one-time link and code Telegram's /web gives
(D30, D77, D118), someone with no Telegram and no email too, and the sign-in it makes is told
in the chat with a way to undo it (D117)."""

import re
import uuid

import httpx
import pytest
from sqlalchemy import func, select, update

from ava.content.tables import users, web_signin_tokens
from ava.metadata.vocabulary import ApprovalStatus
from bot.lines_id import ID as BOT_ID
from whatsapp.lines import ID
from whatsapp.sign_up_lines import ID as SIGN_UP_ID

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.web_harness import Web, web_for
from ..support.whatsapp_fixtures import WEB_URL, new_message_id, text_event
from ..support.whatsapp_people import add_email, connected_person, ready_person, set_status
from ..support.whatsapp_talk import Talk, talk

FROM_AVA = {"X-Requested-With": "ava"}
LINK = re.compile(rf"^{re.escape(WEB_URL)}/#signin=(?P<token>\S+)$", re.MULTILINE)
SIGN_IN_NOTICE = ID.new_sign_in.split("{")[0]
GONE = 410


async def _link_and_code(chat: Talk, lid: str) -> dict[str, str]:
    """What the page posts: the link's token and the code, read from the chat's messages."""
    *_, link, code = await chat.say(lid, "web")  # a first message may bring a summary before
    found = LINK.search(link)
    assert found is not None
    return {"token": found["token"], "code": code}


async def _sign_in(web: Web, posted: dict[str, str]) -> httpx.Response:
    return await web.browser.post("/api/login/link", json=posted, headers=FROM_AVA)


async def _links_kept(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(web_signin_tokens)) or 0


async def _freeze(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(frozen_at=func.now(), frozen_reason="asked")
        )


@pytest.mark.parametrize("telegram_user_id", [4242, None])
async def test_web_brings_the_link_then_the_code_as_a_message_of_its_own(
    databases: Databases, telegram_user_id: int | None
) -> None:
    """WhatsApp copies whole messages, and either one passed on alone signs nobody in."""
    _, lid = await connected_person(databases.app, telegram_user_id=telegram_user_id)
    async with talk(databases.app) as chat:
        *_, link, code = await chat.say(lid, "web")  # yesterday's summary may come first
    assert LINK.search(link) is not None
    assert re.fullmatch(r"\d{6}", code)
    assert code not in link


async def test_a_person_with_only_whatsapp_signs_in_with_the_chats_link_and_code(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat, web_for(chat.ava) as web:
        signed_in = await _sign_in(web, await _link_and_code(chat, lid))
        me = (await web.browser.get("/api/me")).json()
    assert signed_in.status_code == 200
    assert (me["signed_in"], me["status"]) == (True, "approved")
    assert (me["has_telegram"], me["has_only_whatsapp"]) == (False, True)


async def test_the_sign_in_is_told_in_the_chat_and_bukan_saya_ends_it(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat, web_for(chat.ava) as web:
        await _sign_in(web, await _link_and_code(chat, lid))
        told = await chat.say(lid, "bantuan")
        answered = await chat.say(lid, "bukan saya")
        me = (await web.browser.get("/api/me")).json()
    assert any(reply.startswith(SIGN_IN_NOTICE) for reply in told)
    assert answered == [ID.signed_out_everywhere.format(web="web")]
    assert me["signed_in"] is False
    assert web.told_with_buttons == []  # nobody on Telegram to tell


async def test_with_no_telegram_to_tell_the_web_asks_ava_nothing_after_the_link(
    databases: Databases,
) -> None:
    """Ava kept the notice as the link was spent, so a slow Ava can't hold the sign-in up."""
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    asked: list[str] = []

    async def note_path(request: httpx.Request) -> None:
        asked.append(request.url.path)

    async with talk(databases.app) as chat, web_for(chat.ava) as web:
        posted = await _link_and_code(chat, lid)
        chat.ava.event_hooks["request"].append(note_path)
        await _sign_in(web, posted)
    assert asked == ["/v1/signin-links/redeem"]


async def test_someone_with_telegram_too_is_told_there_and_not_on_whatsapp(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=4242)
    async with talk(databases.app) as chat, web_for(chat.ava) as web:
        await _sign_in(web, await _link_and_code(chat, lid))
        after = await chat.say(lid, "bantuan")
    assert len(web.told_with_buttons) == 1
    assert not any(SIGN_IN_NOTICE in reply for reply in after)


async def test_a_wrong_code_is_no_sign_in_so_nothing_is_told(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat, web_for(chat.ava) as web:
        posted = await _link_and_code(chat, lid)
        wrong = f"{(int(posted['code']) + 1) % 1_000_000:06d}"
        refused = await _sign_in(web, {**posted, "code": wrong})
        after = await chat.say(lid, "bantuan")
    assert (refused.status_code, refused.json()["tries_left"]) == (401, 4)
    assert not any(SIGN_IN_NOTICE in reply for reply in after)


async def test_a_second_web_ends_the_first_link(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat, web_for(chat.ava) as web:
        first = await _link_and_code(chat, lid)
        second = await _link_and_code(chat, lid)
        assert (await _sign_in(web, first)).status_code == GONE
        assert (await _sign_in(web, second)).status_code == 200


async def test_a_retried_web_message_keeps_the_link_already_sent(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    event = text_event(lid, "web", message_id=new_message_id())
    async with talk(databases.app) as chat, web_for(chat.ava) as web:
        *_, link, code = await chat.send(event)
        assert await chat.send(event) == []
        found = LINK.search(link)
        assert found is not None
        signed_in = await _sign_in(web, {"token": found["token"], "code": code})
    assert signed_in.status_code == 200


async def test_a_paused_person_still_gets_a_link(databases: Databases) -> None:
    """As on Telegram: a pause stops recording, and they may still see and export their data."""
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    await _freeze(databases, user_id)
    async with talk(databases.app) as chat, web_for(chat.ava) as web:
        assert (await _sign_in(web, await _link_and_code(chat, lid))).status_code == 200


@pytest.mark.parametrize(
    ("status", "heard"),
    [(ApprovalStatus.DECLINED, []), (ApprovalStatus.PENDING, [BOT_ID.still_waiting])],
)
async def test_someone_blocked_or_waiting_gets_no_link(
    databases: Databases, status: ApprovalStatus, heard: list[str]
) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    await set_status(databases.app, user_id, status)
    async with talk(databases.app) as chat:
        assert await chat.say(lid, "web") == heard
    assert await _links_kept(databases) == 0


async def test_someone_whose_deletion_waits_is_told_so_and_gets_no_link(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await chat.say(lid, "hapus data")
        await chat.say(lid, "ya")
        heard = await chat.say(lid, "web")
        asked = await chat.ava.post(f"/v1/people/{user_id}/signin-links", headers=headers())
    assert heard == [SIGN_UP_ID.deleting_waits.format(undo="urungkan")]
    assert asked.status_code == 404
    assert await _links_kept(databases) == 0


async def test_an_account_with_no_chat_gets_no_link(databases: Databases) -> None:
    """The link goes only to the person's own chat, so without one it has nowhere safe to go."""
    user_id = await ready_person(databases.app, telegram_user_id=None)
    await add_email(databases.app, user_id, "rina@example.com")
    async with talk(databases.app) as chat:
        asked = await chat.ava.post(f"/v1/people/{user_id}/signin-links", headers=headers())
    assert asked.status_code == 404
