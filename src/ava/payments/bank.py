"""The bank account people pay to (D133), from the server's own settings and nowhere else.

BANK_NUMBER, BANK_NAME and BANK_PROVIDER are typed on the server by hand. All three or
nothing: with one missing, blank or still CHANGE_ME nobody can sign up, and no page shows
half a card. They are secrets in code (SecretStr), so a repr, an error or a log shows
asterisks; `shown` is the one place that opens them, for the page that shows them.
"""

from dataclasses import dataclass
from typing import Final

from pydantic import BaseModel, SecretStr

from ava.settings import AvaSettings

PLACEHOLDER: Final = "CHANGE_ME"  # what env.example holds


class PayToResponse(BaseModel):
    """The account as a person with an unpaid request sees it."""

    number: str  # text, so a leading zero stays
    name: str
    provider: str
    qr_url: str | None = None  # None until there is a merchant QR (QRIS)


@dataclass(frozen=True)
class BankAccount:
    number: SecretStr
    name: SecretStr
    provider: SecretStr

    def shown(self) -> PayToResponse:
        return PayToResponse(
            number=self.number.get_secret_value(),
            name=self.name.get_secret_value(),
            provider=self.provider.get_secret_value(),
        )


def _filled_in(value: SecretStr | None) -> SecretStr | None:
    text = "" if value is None else value.get_secret_value().strip()
    return None if text in ("", PLACEHOLDER) else SecretStr(text)


def bank_account(settings: AvaSettings) -> BankAccount | None:
    """The account, or None while any of the three isn't filled in."""
    number = _filled_in(settings.bank_number)
    name = _filled_in(settings.bank_name)
    provider = _filled_in(settings.bank_provider)
    if number is None or name is None or provider is None:
        return None
    return BankAccount(number, name, provider)
