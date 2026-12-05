"""Checking Telegram's login widget data (D21): signed by Telegram, and fresh.

Telegram signs the widget's fields with a key derived from the bot's token,
so only data that came from Telegram for this bot passes. aiogram's
`check_signature` does the HMAC; this module adds the age check and turns the
fields into the person. Every field Telegram sent is checked, unknown ones
too, so a field added or changed by anyone else breaks the signature.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from aiogram.utils.auth_widget import check_signature

# Long enough to finish signing in, short enough that a copied login can't be replayed later.
MAX_LOGIN_AGE = timedelta(hours=1)
CLOCK_SKEW = timedelta(minutes=1)  # Telegram's clock and the server's may differ a little


class LoginRefusedError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason  # forged, stale or incomplete


@dataclass(frozen=True)
class TelegramLogin:
    telegram_user_id: int
    display_name: str
    username: str | None


def _signed_time(fields: dict[str, str | int]) -> datetime:
    auth_date = str(fields.get("auth_date", ""))
    if not auth_date.isdigit():
        raise LoginRefusedError("incomplete")
    return datetime.fromtimestamp(int(auth_date), tz=UTC)


def verify_login(data: dict[str, str | int], bot_token: str, now: datetime) -> TelegramLogin:
    """The person, if Telegram signed this data for our bot within the last hour."""
    fields = dict(data)
    signature = fields.pop("hash", None)
    if not isinstance(signature, str) or not check_signature(bot_token, signature, **fields):
        raise LoginRefusedError("forged")
    age = now - _signed_time(fields)
    if age > MAX_LOGIN_AGE or age < -CLOCK_SKEW:
        raise LoginRefusedError("stale")
    telegram_user_id = fields.get("id")
    first_name = fields.get("first_name")
    if not str(telegram_user_id).isdigit() or not first_name:
        raise LoginRefusedError("incomplete")
    display_name = " ".join(str(part) for part in (first_name, fields.get("last_name")) if part)
    username = fields.get("username")
    return TelegramLogin(
        int(str(telegram_user_id)), display_name, str(username) if username else None
    )
