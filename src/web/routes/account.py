"""Signing in with Telegram, who is signed in, signing out, and deleting one's data.

POST   /api/login     Telegram's widget data → a session (D21); a newcomer, only with
                      ?sign_up=true (Create an account), accepts next (D35); on Sign in a
                      Telegram on no account opens nothing and answers no_account
GET    /api/me        who is signed in (their name too), their status, the agreement, the CSRF token
POST   /api/logout    end the session
POST   /api/home-currency  change the currency plain amounts are read in (D39)
GET    /api/daily-summary  whether the daily summary comes, and when (D42)
POST   /api/daily-summary  turn it on or off, or change its time
POST   /api/setup     the first setup's answers, or none to skip it (D43)
GET    /api/daily-summary/preview  today so far, as the bot would send it
GET    /api/deletion  whether one is pending, and whether a payment's record would stay (D145)
POST   /api/deletion  delete my data (after the 3-day grace period)
DELETE /api/deletion  undo that
"""

from datetime import UTC, datetime
from typing import Annotated, Literal, NotRequired, TypedDict

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.agreement import Language
from ava.limits.budget import spend_day
from ava.offered_languages import FALLBACK_LANGUAGE
from ava.plans.catalog import PLANS, PlanName
from ava.plans.plan_on import plans_are_on
from ava.plans.unpaid import FROZEN_FOR, GRACE_DAYS
from ava_client.email import PersonStatus
from bot.daily_summary import summary_message
from bot.language import offered
from bot.replies import LINES
from web.login import LoginRefusedError, TelegramLogin, verify_login
from web.routes.agreement import NewcomerJson, unaccepted_newcomer
from web.sessions import (
    Change,
    LoginChange,
    Person,
    carry_session,
    drop_expired_session,
    from_ava_page,
    keep_no_account_telegram,
    proven_email,
    start_newcomer_session,
    start_session,
    telegram_id_of,
)
from web.signin_notice import send_signin_notice
from web.state import SessionEndedError, forwarded, web_state

router = APIRouter()
NOT_FOUND = 404
OK = 200
# Only after Telegram signed the login, so only its holder learns it.
NO_ACCOUNT = {"detail": "no Yosan account uses this Telegram", "reason": "no_account"}
DEFAULT_CURRENCY = "IDR"


class AvaPersonJson(TypedDict):
    """Ava's answer for the session's person: GET /v1/people/telegram/{id} for a Telegram
    sign-in, or GET /v1/people/{user_id}/account (ava_client.email.AccountResponse), which
    has these fields and more."""

    user_id: str
    status: PersonStatus
    display_name: str | None  # None once blocked (D91), or before Telegram gave one
    username: str | None  # None when their Telegram has no @name
    needs_agreement: bool
    needs_setup: bool
    chosen_language: str | None  # None until they pick one in the setup or on Account
    is_frozen: bool  # the admin froze the account at their request (D102)
    yosan_username: str | None  # their username in Yosan (D144); None: not set yet
    needs_username: bool  # the page asks for one before the app opens
    telegram_user_id: NotRequired[int | None]  # only in the answer by user id
    has_chat: NotRequired[bool]  # Telegram or WhatsApp; only in the answer by user id


# Who /api/me answers for: someone Ava knows, or a newcomer whose cookie is all there is.
type SignedInPerson = AvaPersonJson | NewcomerJson


class SignUpOffer(BaseModel):
    """What Yosan costs after the free month, and what not paying leads to (D160): said on the
    page before anyone signs up, from Ava's catalogue and its freeze days."""

    price_minor: int  # a month, in the currency's smallest unit
    currency: str
    extra_days: int  # after the free month or a paid plan, before the freeze
    frozen_days: int  # from the first frozen day to the deletion


class BotSettingsResponse(BaseModel):
    """What the page needs before anyone signs in: the bot to sign in with, and Turnstile."""

    bot_username: str | None  # None while TELEGRAM_BOT_USERNAME is unset
    bot_id: str | None  # the token's public half; None while TELEGRAM_BOT_TOKEN is unset
    turnstile_site_key: str | None  # public, for the page's widget; None while unset
    email_signin: bool  # EMAIL_SIGNIN_ON and a Turnstile key: the page offers email
    web_signup: bool  # and WEB_SIGNUP_ON: an email on no account may open one (D94)
    # The languages the page's pickers offer, and the one a page in another shows (D154):
    # Ava's list, asked for when the web back end starts (bot/language.py: offered).
    languages: list[Language]
    fallback_language: Language
    support_email: str | None  # whom to write to for help; None: not set, so no page names it
    offer: SignUpOffer | None  # None while PLANS_START_ON is unset: nothing is promised yet


class SignedOutResponse(BotSettingsResponse):
    """/api/me with no one signed in."""

    signed_in: Literal[False] = False


class MeResponse(BotSettingsResponse):
    """/api/me for the signed-in person: who they are, and what the page should offer."""

    signed_in: Literal[True] = True
    status: PersonStatus | Literal["unregistered"]  # unregistered: hasn't accepted (D35)
    needs_agreement: bool
    needs_setup: bool
    is_frozen: bool  # paused at their request (D102): the banner shows, Add and Ask are off
    needs_username: bool  # after the agreement, before the app (D144)
    yosan_username: str | None  # None: not set yet, or a newcomer with no account yet
    language: str | None  # the one they chose; None until they choose
    display_name: str | None
    username: str | None
    home_currency: str
    delete_after: str | None  # ISO time their asked-for deletion happens; None if none
    is_admin: bool
    has_telegram: bool
    has_only_whatsapp: bool  # their one chat, so the page names WhatsApp, not Telegram (D118)
    reports: bool  # REPORTS_ON: the page offers "Laporkan / Usulkan" (D98)
    plans: bool  # PLANS_START_ON has come (WIB): the menu offers Paket (D135)
    csrf_token: str


@router.post("/api/login", dependencies=[Depends(from_ava_page)], response_model=None)
async def login(
    request: Request,
    telegram_login: Annotated[dict[str, str | int], Body()],
    sign_up: Annotated[bool, Query()] = False,
) -> dict[str, str] | JSONResponse:
    """`sign_up` is in the query because Telegram's signature covers every body field.
    False is Sign in, the safe default: it never starts a newcomer."""
    state = web_state(request)
    bot_token = state.settings.require(state.settings.telegram_bot_token, "TELEGRAM_BOT_TOKEN")
    try:
        person = verify_login(telegram_login, bot_token, datetime.now(UTC))
    except LoginRefusedError as refusal:
        raise HTTPException(
            status_code=401, detail=f"Telegram login refused: {refusal.reason}"
        ) from None
    registered = await state.ava.person(
        person.telegram_user_id, person.display_name, person.username
    )
    if registered.user_id is None:
        return _no_account_yet(request, person, registered.status, is_sign_up=sign_up)
    csrf_token = start_session(request, registered.user_id, person.telegram_user_id)
    await send_signin_notice(request, registered.user_id)
    return {"status": registered.status, "csrf_token": csrf_token}


def _no_account_yet(
    request: Request, person: TelegramLogin, status: str, *, is_sign_up: bool
) -> dict[str, str] | JSONResponse:
    """A Telegram Yosan doesn't keep. Only Create an account starts a newcomer; on Sign in
    nothing opens, and the login is kept for the page's "Create an account"."""
    if not is_sign_up:
        keep_no_account_telegram(request, person)
        return JSONResponse(NO_ACCOUNT, status_code=NOT_FOUND)
    # D35: nothing is kept until they accept; their login waits in the cookie alone.
    return {"status": status, "csrf_token": start_newcomer_session(request, person)}


async def _signed_in_person(request: Request) -> SignedInPerson | None:
    """Ava's current answer for the session's person, or None after a deletion.

    A Telegram sign-in is looked up by its Telegram id; a newcomer who hasn't accepted the
    agreement is answered from their cookie (D35), and once Ava knows them the session
    gets their id. An email sign-up has no Telegram id until it connects one, so it is
    looked up by user id (D73).
    """
    drop_expired_session(request)
    carry_session(request)
    telegram_user_id = telegram_id_of(request)
    user_id = request.session.get("user_id")
    if telegram_user_id is not None:
        path = f"/v1/people/telegram/{telegram_user_id}"
    elif isinstance(user_id, str):
        path = f"/v1/people/{user_id}/account"
    elif proven_email(request) is not None:
        return unaccepted_newcomer(request)  # by email (D94): no name until a chat connects
    else:
        return None
    try:
        response = await web_state(request).ava.call("GET", path)
    except SessionEndedError:
        request.session.clear()  # signed out everywhere: this page shows sign-in again
        return None
    if response.status_code == NOT_FOUND:
        if "user_id" not in request.session:
            return unaccepted_newcomer(request)
        request.session.clear()
        return None
    response.raise_for_status()
    person: AvaPersonJson = response.json()
    request.session["user_id"] = person["user_id"]
    connected_telegram_id = person.get("telegram_user_id")
    if telegram_user_id is None and connected_telegram_id is not None:
        # Connected in the bot since (D73): from now on the session is a Telegram one too.
        request.session["telegram_user_id"] = int(connected_telegram_id)
    return person


def _bot_id(bot_token: str | None) -> str | None:
    """The bot's public numeric id, the part of the token before the colon.

    The page's Telegram.Login.auth call needs it; the part after the colon is the
    secret and never leaves the server.
    """
    return bot_token.split(":", 1)[0] if bot_token and ":" in bot_token else None


@router.get("/api/me", response_model=MeResponse | SignedOutResponse)
async def me(request: Request) -> MeResponse | SignedOutResponse:
    settings = web_state(request).settings
    email_signin = settings.email_signin_on and settings.turnstile_site_key is not None
    bot = BotSettingsResponse(
        bot_username=settings.telegram_bot_username,
        bot_id=_bot_id(settings.telegram_bot_token),
        turnstile_site_key=settings.turnstile_site_key,
        email_signin=email_signin,
        web_signup=email_signin and settings.web_signup_on,
        languages=list(offered()),
        fallback_language=FALLBACK_LANGUAGE,
        support_email=settings.support_email,
        offer=_sign_up_offer() if settings.plans_start_on else None,
    )
    person = await _signed_in_person(request)
    if person is None:
        return SignedOutResponse(**bot.model_dump())
    telegram_user_id = telegram_id_of(request)
    return MeResponse(
        status=person["status"],
        needs_agreement=person["needs_agreement"],
        needs_setup=person.get("needs_setup", False),
        needs_username=person.get("needs_username", False),
        yosan_username=person.get("yosan_username"),
        is_frozen=person.get("is_frozen", False),
        language=person.get("chosen_language"),
        display_name=person.get("display_name"),
        username=person.get("username"),
        home_currency=await _home_currency(request, person),
        delete_after=await _pending_deletion(request, person),
        is_admin=telegram_user_id is not None and settings.admin_telegram_id == telegram_user_id,
        has_telegram=telegram_user_id is not None,
        has_only_whatsapp=telegram_user_id is None and person.get("has_chat", False),
        reports=settings.reports_on,
        plans=plans_are_on(settings.plans_start_on, spend_day(datetime.now(UTC))),
        csrf_token=request.session["csrf_token"],
        **bot.model_dump(),
    )


def _sign_up_offer() -> SignUpOffer:
    """Shown as soon as plans have a start day, even one ahead: whoever joins before it pays
    too, a month after it."""
    plan = PLANS[PlanName.PRIBADI]
    return SignUpOffer(
        price_minor=plan.price_minor,
        currency=plan.currency,
        extra_days=GRACE_DAYS,
        frozen_days=FROZEN_FOR.days,
    )


async def _home_currency(request: Request, person: SignedInPerson) -> str:
    """Rupiah until Ava knows the person: a newcomer who hasn't accepted has no row yet."""
    user_id = person.get("user_id")
    if user_id is None:
        return DEFAULT_CURRENCY
    response = await web_state(request).ava.call("GET", f"/v1/people/{user_id}/home-currency")
    return response.json()["home_currency"] if response.is_success else DEFAULT_CURRENCY


async def _pending_deletion(request: Request, person: SignedInPerson) -> str | None:
    """When the person's asked-for deletion takes effect, so Account can offer the undo."""
    user_id = person.get("user_id")
    if user_id is None:
        return None
    response = await web_state(request).ava.call("GET", f"/v1/deletions/user/{user_id}")
    return response.json()["delete_after"] if response.is_success else None


class SetupBody(BaseModel):
    """Every value is one of a few, picked with buttons; the time is checked by Ava."""

    language: Literal["en", "id", "ja"] | None = None
    home_currency: Literal["IDR", "JPY"] | None = None
    summary_at: str | None = Field(default=None, max_length=5)  # "21:30"
    is_summary_enabled: bool | None = None
    time_zone: Literal["WIB", "WITA", "WIT", "JST"] | None = None


@router.post("/api/setup")
async def save_setup(request: Request, person: Change, body: SetupBody) -> JSONResponse:
    path = f"/v1/people/{person.user_id}/setup"
    answers = body.model_dump(exclude_none=True)
    return forwarded(await web_state(request).ava.call("PUT", path, body=answers))


class HomeCurrencyBody(BaseModel):
    home_currency: str  # IDR or JPY; Ava checks it


@router.post("/api/home-currency")
async def change_home_currency(
    request: Request, person: Change, body: HomeCurrencyBody
) -> JSONResponse:
    path = f"/v1/people/{person.user_id}/home-currency"
    return forwarded(await web_state(request).ava.call("PUT", path, body=body.model_dump()))


@router.get("/api/daily-summary")
async def daily_summary(request: Request, person: Person) -> JSONResponse:
    path = f"/v1/people/{person.user_id}/daily-summary"
    return forwarded(await web_state(request).ava.call("GET", path))


@router.get("/api/daily-summary/preview")
async def daily_summary_preview(request: Request, person: Person) -> JSONResponse:
    """The bot's own template, in the language the bot would send it in, so the preview is
    exactly the message (without Telegram's bold)."""
    path = f"/v1/people/{person.user_id}/daily-summary/preview"
    answer = await web_state(request).ava.call("GET", path)
    if answer.status_code != OK:
        return forwarded(answer)
    summary = answer.json()
    lines = LINES.get(summary["language"] or "en", LINES["en"])
    text, _entities = summary_message(summary, lines).render()
    return JSONResponse({"text": text})


class DailySummaryBody(BaseModel):
    is_enabled: bool | None = None
    at: str | None = Field(default=None, max_length=5)  # "21:30"; Ava checks it


@router.post("/api/daily-summary")
async def change_daily_summary(
    request: Request, person: Change, body: DailySummaryBody
) -> JSONResponse:
    path = f"/v1/people/{person.user_id}/daily-summary"
    changes = body.model_dump(exclude_none=True)
    return forwarded(await web_state(request).ava.call("PUT", path, body=changes))


@router.post("/api/logout")
async def logout(request: Request, _telegram_user_id: LoginChange) -> dict[str, str]:
    """Also for a newcomer who declines the agreement: their cookie was all there was."""
    request.session.clear()
    return {"status": "signed_out"}


@router.get("/api/deletion")
async def read_deletion(request: Request, person: Person) -> JSONResponse:
    path = f"/v1/deletions/user/{person.user_id}"
    return forwarded(await web_state(request).ava.call("GET", path))


@router.post("/api/deletion")
async def delete_my_data(request: Request, person: Change) -> JSONResponse:
    body = {"owner_kind": "user", "owner_id": person.user_id}
    return forwarded(await web_state(request).ava.call("POST", "/v1/deletions", body=body))


@router.delete("/api/deletion")
async def undo_deletion(request: Request, person: Change) -> JSONResponse:
    path = f"/v1/deletions/user/{person.user_id}"
    return forwarded(await web_state(request).ava.call("DELETE", path))
