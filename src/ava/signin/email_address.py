"""An email address as sign-in uses it (D74): checked, folded into one key per inbox, masked.

- `checked_email` is the address as typed, trimmed, with its domain lower-cased, or None
  when it isn't an address. No DNS lookup: the code itself proves the inbox works.
- `email_key` is what "one account per email" compares. Case never matters, and Gmail
  ignores dots and anything after `+` in its addresses, so `R.ina+yosan@gmail.com` and
  `rina@googlemail.com` are one inbox and one account. Other providers' `+` tags are
  left alone: not every provider treats them as aliases.
- `masked_email` is how a chat shows an address it must not reveal: `r***@gmail.com`.

Codes and notices always go to the address as typed, never to the key.
"""

from email_validator import EmailNotValidError, validate_email

GMAIL_DOMAINS = frozenset({"gmail.com", "googlemail.com"})
GMAIL = "gmail.com"
MASK = "***"


def checked_email(typed: str) -> str | None:
    try:
        valid = validate_email(typed.strip(), check_deliverability=False)
    except EmailNotValidError:
        return None
    return valid.normalized


def email_key(address: str) -> str:
    local, _, domain = address.strip().lower().rpartition("@")
    if domain in GMAIL_DOMAINS:
        local = local.split("+", 1)[0].replace(".", "")
        domain = GMAIL
    return f"{local}@{domain}"


def masked_email(address: str) -> str:
    local, _, domain = address.rpartition("@")
    return f"{local[:1]}{MASK}@{domain}"
