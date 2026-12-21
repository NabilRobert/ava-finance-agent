"""What the front ends share about signing in to the web (D30, 2.2)."""

from contextvars import ContextVar
from dataclasses import dataclass

# The web session a call is made for, "<user_id> <signed_in_at>", set by the web back end
# for each request (web/sessions.py). Ava refuses a session signed out everywhere
# (ava/signin/web_sessions.py). Unset for the bot, whose calls carry no session.
WEB_SESSION: ContextVar[str | None] = ContextVar("web_session", default=None)
WEB_SESSION_HEADER = "X-Web-Session"


@dataclass(frozen=True)
class SigninLink:
    """A /web link's two halves: the token goes in the link, the code under it."""

    token: str
    code: str
