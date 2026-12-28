"""The signed-in person's Yosan username (D144): Ava's, passed on.

GET  /api/username             theirs, a free suggestion, and the changes left
GET  /api/username/check?name= whether a name could be theirs; CHECKS_PER_MINUTE a person
POST /api/username             save it (with the page's CSRF token)

Only a signed-in person Ava knows reaches these, so nobody outside Yosan can ask which
names are used; the limit stops a signed-in one listing them. Ava normalises, checks and
counts the change limit; the web never decides.
"""

from typing import Annotated, Final

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from limits import RateLimitItemPerMinute
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter

from ava.api.usernames import TYPED_MAX_LENGTH, UsernameBody
from web.sessions import Change, Person
from web.state import forwarded, web_state

router = APIRouter()
# A person typing checks after each pause; 30 a minute is far more than typing needs.
CHECKS_PER_MINUTE: Final = 30
TOO_MANY_CHECKS: Final = 429
# One process serves the web, so a limit kept in its memory is the whole limit; a restart
# forgives a minute's checks, which lists nobody.
_checks = MovingWindowRateLimiter(MemoryStorage())
_check_limit = RateLimitItemPerMinute(CHECKS_PER_MINUTE)


def _path(user_id: str, rest: str = "") -> str:
    return f"/v1/people/{user_id}/username{rest}"


@router.get("/api/username")
async def my_username(request: Request, person: Person) -> JSONResponse:
    return forwarded(await web_state(request).ava.call("GET", _path(person.user_id)))


@router.get("/api/username/check")
async def check_username(
    request: Request,
    person: Person,
    name: Annotated[str, Query(max_length=TYPED_MAX_LENGTH)],
) -> JSONResponse:
    if not _checks.hit(_check_limit, person.user_id, "username check"):
        return JSONResponse({"status": "too_many_checks"}, status_code=TOO_MANY_CHECKS)
    response = await web_state(request).ava.call(
        "GET", _path(person.user_id, "/check"), params={"name": name}
    )
    return forwarded(response)


@router.post("/api/username")
async def save_username(request: Request, person: Change, typed: UsernameBody) -> JSONResponse:
    """Ava's own body; the page never sends only_if_unset, which is Telegram's button's."""
    body: dict[str, object] = {"username": typed.username}
    return forwarded(await web_state(request).ava.call("POST", _path(person.user_id), body=body))
