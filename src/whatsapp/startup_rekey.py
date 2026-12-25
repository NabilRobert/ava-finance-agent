"""The clean-up of rows still keyed by a number, run once each time the service starts (bug 125).

Ava keeps a few people under `<number>@c.us`, from before chats needed a LID to sign up or
connect (D71). Once WAHA's session is WORKING, this asks Ava for those numbers, asks WAHA
which LID holds each now, and hands the answers back: Ava moves each row onto its LID, or
drops it when the number is now another account's (ava/whatsapp/rekey.py).

It must never cost a reply, so:
- it runs as a background task started by the lifespan, never awaited by a webhook;
- WAHA is asked one number at a time, before Ava opens its one short transaction, so no row
  is locked while WAHA answers;
- any failure ends the run with a log line naming only the error's type, and the next start
  tries again; cancelling it at shutdown is let through;
- it logs counts only: never a number, LID or person.

`ava whatsapp-rekey-numbers` does the same from the server's shell, with a dry run.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Final, Protocol

import httpx

from whatsapp.ban_watch import WORKING
from whatsapp.gateway import Gateway
from whatsapp.waha import LID_SUFFIX, PHONE_SUFFIX

log = logging.getLogger(__name__)

SECONDS_BETWEEN_CHECKS: Final = 10.0
WORKING_CHECKS: Final = 60  # 10 minutes for a session to link before this start gives up
COUNTED: Final = ("rekeyed", "no_lid", "taken", "shared_lid", "lookup_failed")

Sleep = Callable[[float], Awaitable[None]]


class NumberRows(Protocol):
    """The two Ava calls the clean-up makes (ava_client/whatsapp.py: WhatsApp)."""

    async def number_phones(self) -> list[str]: ...

    async def rekey_numbers(self, lids: Mapping[str, str | None]) -> dict[str, int]: ...


async def rekey_at_startup(
    gateway: Gateway, number_rows: NumberRows, sleep: Sleep = asyncio.sleep
) -> None:
    """The whole run, from waiting for WAHA to the counts in the log. Never raises."""
    try:
        if not await _wait_until_working(gateway, sleep):
            log.warning("whatsapp_startup_rekey_skipped waited_for=%s", WORKING)
            return
        phones = await number_rows.number_phones()
        if not phones:
            return
        counts = await number_rows.rekey_numbers(await _look_up_lids(gateway, phones))
    except Exception as error:  # anything at all: a failed clean-up must never stop replies
        log.warning("whatsapp_startup_rekey_failed error_type=%s", type(error).__name__)
        return
    # WARNING, as the service's other lines, so it shows: uvicorn sets up no INFO handler.
    log.warning("whatsapp_startup_rekey %s", " ".join(f"{n}={counts.get(n, 0)}" for n in COUNTED))


async def _wait_until_working(gateway: Gateway, sleep: Sleep) -> bool:
    """Whether WAHA's session became WORKING within WORKING_CHECKS checks."""
    for _ in range(WORKING_CHECKS):
        try:
            if await gateway.session_status() == WORKING:
                return True
        except httpx.HTTPError:  # WAHA still starting: ask again
            pass
        await sleep(SECONDS_BETWEEN_CHECKS)
    return False


async def _look_up_lids(gateway: Gateway, phones: list[str]) -> dict[str, str | None]:
    """Each number's LID, or None when WAHA pairs it with none. A number WAHA failed on is
    left out, so Ava counts it as a failed lookup and leaves its row for the next start."""
    lids: dict[str, str | None] = {}
    for phone in phones:
        try:
            sender = await gateway.identify(f"{phone}{PHONE_SUFFIX}")
        except (httpx.HTTPError, ValueError, KeyError):  # down, refusing, or unreadable
            continue
        lids[phone] = sender.whatsapp_id if sender.whatsapp_id.endswith(LID_SUFFIX) else None
    return lids
