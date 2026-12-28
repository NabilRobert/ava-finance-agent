"""The PLANS_START_ON setting's type, shared by Ava's and the web's settings (D129).

It is typed by hand on the server, so `AVA_PLANS_START_ON=` with nothing after it, or only
spaces, means "not set": plans off, as if the line were missing. Anything else must be a
date such as 2027-01-15; a typo stops start-up and says how to write it, rather than
leaving plans silently off.
"""

from datetime import date
from typing import Annotated, Final

from pydantic import BeforeValidator

BAD_START_DATE: Final = (
    "AVA_PLANS_START_ON must be a date written as 2027-01-15, or empty to leave plans off"
)


def read_start_date(value: object) -> object:
    """Blank text is unset; other text must be an ISO date. Dates and None pass as they are."""
    if not isinstance(value, str):
        return value
    if value.strip() == "":
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise ValueError(BAD_START_DATE) from None


type PlansStartOn = Annotated[date | None, BeforeValidator(read_start_date)]
