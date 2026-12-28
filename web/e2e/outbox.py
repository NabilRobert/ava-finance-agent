"""The outbox and the bot's side of Telegram, for the Playwright journeys. TEST ONLY.

A small app of its own on a loopback port (stack.py starts it beside the web), so the web
app gains no route. Playwright calls it from the test runner, never from the page:
- GET  /code?to=...         the last code the fake sender kept for that address;
- POST /telegram-login      Telegram's login widget data for an id, signed with the stack's
                            bot token as Telegram signs it (web_harness.signed_login);
- POST /bot/connect         what the bot does with a Connect link: claim it, then Connect or
                            Not me, as bot/connect_chat.py calls Ava;
- POST /bot/web-link        the bot's /web: a one-time link and its code (D30);
- POST /people/telegram     an approved person with a Telegram, set up, with a username; or, on
                            request, as they were before paid plans (agreement v10, none);
- POST /people/email        the same with a verified email and, if given, a password.
People are registered through Ava's API as the bot registers them, then let in and given an
email in the database, as the pytest helpers do (tests/support/whatsapp_people.py).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.agreement import CURRENT_VERSION
from ava.content.account_tables import account_emails
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users
from ava.signin.email_sender import FakeEmailSender
from ava.signin.passwords import hash_password
from ava_client import Accepting, AvaClient
from tests.support.ava_client import CALLER_KEY
from tests.support.web_harness import signed_login

OK = 200
NOT_FOUND = 404
VERSION_BEFORE_PLANS = 10  # the newest agreement that says nothing about paying (D139)
CONNECT_PREFIX = "connect_"  # the page's link is t.me/<bot>?start=connect_<token>


@dataclass(frozen=True)
class Bot:
    """Ava as the web and the bot reach it, the owner login for letting people in, and the
    fake sender's outbox."""

    http: httpx.AsyncClient
    owner: AsyncEngine
    sender: FakeEmailSender

    @property
    def ava(self) -> AvaClient:
        return AvaClient(self.http, CALLER_KEY, "telegram")


class TelegramBody(BaseModel):
    telegram_id: int
    name: str | None = None  # None: the stack's Telegram name, "Tester"
    is_from_before_plans: bool = False  # owes the newest agreement, and has no username yet


class ConnectBody(BaseModel):
    link: str  # the Connect page's t.me link, or just its token
    telegram_id: int
    approve: bool = True  # Connect; False is Not me


class EmailPersonBody(BaseModel):
    telegram_id: int
    email: str
    password: str | None = None  # None: code sign-in only
    name: str | None = None  # None: the stack's Telegram name, "Tester"


class CodeAnswer(BaseModel):
    code: str


class ConnectAnswer(BaseModel):
    claim_status: int
    confirm_status: int | None  # None: the claim was refused, so the bot never asked
    status: str | None  # "connected" or "declined" when confirmed; None otherwise


class WebLinkAnswer(BaseModel):
    path: str  # "/#signin=<token>", as the bot's link opens the page
    code: str


class PersonAnswer(BaseModel):
    user_id: str


async def let_in(bot: Bot, telegram_id: int, name: str | None = None) -> uuid.UUID:
    """Registered as the bot registers someone who accepted, then approved and set up."""
    login = signed_login(telegram_id)
    first_name = name or str(login["first_name"])
    person = await bot.ava.person(
        telegram_id, first_name, str(login["username"]), Accepting(CURRENT_VERSION)
    )
    if person.user_id is None:
        raise HTTPException(status_code=500, detail=f"Ava registered no one for {telegram_id}")
    user_id = uuid.UUID(person.user_id)
    async with bot.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(
                approval_status="approved",
                setup_done_at=datetime.now(UTC),
                yosan_username=f"tester.e2e{telegram_id:0>10}",  # 20 letters: the longest allowed
            )
        )
    return user_id


async def back_to_before_plans(bot: Bot, user_id: uuid.UUID) -> None:
    """As everyone was the day before paid plans: v10 accepted, no Yosan username (D144)."""
    accepted = agreement_acceptances.c.user_id == user_id
    async with bot.owner.begin() as connection:
        await connection.execute(
            update(agreement_acceptances).where(accepted).values(version=VERSION_BEFORE_PLANS)
        )
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(yosan_username=None)
        )


async def add_email(bot: Bot, user_id: uuid.UUID, body: EmailPersonBody) -> None:
    now = datetime.now(UTC)
    password_hash = None if body.password is None else await hash_password(body.password)
    async with bot.owner.begin() as connection:
        await connection.execute(
            account_emails.insert().values(
                user_id=user_id,
                email=body.email,
                email_key=body.email.lower(),
                verified_at=now,
                password_hash=password_hash,
                password_set_at=None if password_hash is None else now,
            )
        )


async def connect(bot: Bot, body: ConnectBody) -> ConnectAnswer:
    token = body.link.rsplit(CONNECT_PREFIX, 1)[-1].strip()
    claim = await bot.ava.call(
        "POST",
        "/v1/chat-connect/claim",
        body={"token": token, "telegram_user_id": body.telegram_id},
    )
    if claim.status_code != OK:
        return ConnectAnswer(claim_status=claim.status_code, confirm_status=None, status=None)
    login = signed_login(body.telegram_id)
    confirm = await bot.ava.call(
        "POST",
        "/v1/chat-connect/confirm",
        body={
            "token": token,
            "telegram_user_id": body.telegram_id,
            "approve": body.approve,
            "display_name": login["first_name"],
            "username": login["username"],
        },
    )
    status = None
    if confirm.status_code == OK:
        answer: dict[str, object] = confirm.json()
        status = str(answer.get("status"))
    return ConnectAnswer(claim_status=OK, confirm_status=confirm.status_code, status=status)


def outbox_app(bot: Bot) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/code")
    async def code(to: str) -> CodeAnswer:
        kept = [email for email in bot.sender.sent if email.to.lower() == to.lower()]
        if not kept:
            raise HTTPException(status_code=NOT_FOUND, detail=f"no code was sent to {to} yet")
        return CodeAnswer(code=kept[-1].code)

    @app.post("/telegram-login")
    async def telegram_login(body: TelegramBody) -> dict[str, str | int]:
        return signed_login(body.telegram_id)

    @app.post("/bot/connect")
    async def bot_connect(body: ConnectBody) -> ConnectAnswer:
        return await connect(bot, body)

    @app.post("/bot/web-link")
    async def bot_web_link(body: TelegramBody) -> WebLinkAnswer:
        login = signed_login(body.telegram_id)
        person = await bot.ava.person(
            body.telegram_id, str(login["first_name"]), str(login["username"])
        )
        if person.user_id is None or person.status != "approved":
            raise HTTPException(
                status_code=NOT_FOUND, detail=f"{body.telegram_id} has no approved account"
            )
        link = await bot.ava.signin_link(person.user_id)
        return WebLinkAnswer(path=f"/#signin={link.token}", code=link.code)

    @app.post("/people/telegram")
    async def telegram_person(body: TelegramBody) -> PersonAnswer:
        user_id = await let_in(bot, body.telegram_id, body.name)
        if body.is_from_before_plans:
            await back_to_before_plans(bot, user_id)
        return PersonAnswer(user_id=str(user_id))

    @app.post("/people/email")
    async def email_person(body: EmailPersonBody) -> PersonAnswer:
        user_id = await let_in(bot, body.telegram_id, body.name)
        await add_email(bot, user_id, body)
        return PersonAnswer(user_id=str(user_id))

    return app
