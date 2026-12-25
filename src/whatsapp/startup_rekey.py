"""The clean-up of rows still keyed by a number, run once each time the service starts (bug 125).

Ava keeps a few people under `<number>@c.us`, from before chats needed a LID to sign up or
connect (D71). Once WAHA's session is WORKING, this asks Ava for the numbers due a lookup,
asks WAHA which LID holds each now, and hands the answers back: Ava moves each row onto its
LID, or leaves one whose number is another account's and flags it, so the admin, alerted
here once per row, reconciles it by hand (ava/whatsapp/rekey.py).

It must never cost a reply, nor the number, so:
- it runs as a background task started by the lifespan, never awaited by a webhook;
- WAHA is asked one number at a time, a few seconds apart, at most MAX_LOOKUPS_PER_START
  per start, before Ava opens its one short transaction, so no row is locked meanwhile.
  Ava hands out a number WAHA answered for again only a day later (ASK_AGAIN_AFTER);
- any failure ends the run with a log line naming only the error's type, and the next start
  tries again; cancelling it at shutdown is let through;
- it logs counts, plus Yosan ids for a flagged row: never a number or LID.

`ava whatsapp-rekey-numbers` shows the same counts for every row, from the server's shell.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final, Protocol, get_args

import httpx

from ava.whatsapp.waha_lids import UnreadableLookupError
from ava_client.whatsapp import FlaggedRowJson, RekeyJson, RekeyOutcomeName
from pipeline.alerts import Alerts
from whatsapp.ban_watch import WORKING
from whatsapp.gateway import Gateway
from whatsapp.limits import REPLIES_PER_MINUTE

log = logging.getLogger(__name__)

SECONDS_BETWEEN_CHECKS: Final = 10.0
WORKING_CHECKS: Final = 60  # 10 minutes for a session to link before this start gives up
# On GOWS a number WAHA doesn't know is asked of WhatsApp's servers, and bursts from one
# number are what get it banned (D69). So lookups go no faster than replies may (20 a
# minute), and a start asks at most this many; the rest wait for later starts, never-asked
# rows first. Rows like these are few: none have been made since bug hunt 115.
SECONDS_BETWEEN_LOOKUPS: Final = 60 / REPLIES_PER_MINUTE
MAX_LOOKUPS_PER_START: Final = 30
COUNTED: Final[tuple[RekeyOutcomeName, ...]] = get_args(RekeyOutcomeName)

Sleep = Callable[[float], Awaitable[None]]


class NumberRows(Protocol):
    """The two Ava calls the clean-up makes (ava_client/whatsapp.py: WhatsApp)."""

    async def number_phones(self) -> list[str]: ...

    async def rekey_numbers(
        self, lids: Mapping[str, str | None], failed: Sequence[str]
    ) -> RekeyJson: ...


@dataclass
class Lookups:
    """What WAHA said about each number asked: its LID, None for none, or failed."""

    lids: dict[str, str | None] = field(default_factory=dict[str, str | None])
    failed: list[str] = field(default_factory=list[str])


async def rekey_at_startup(
    gateway: Gateway, number_rows: NumberRows, alerts: Alerts, sleep: Sleep = asyncio.sleep
) -> None:
    """The whole run, from waiting for WAHA to the counts in the log. Never raises."""
    try:
        if not await _wait_until_working(gateway, sleep):
            log.warning("whatsapp_startup_rekey_skipped waited_for=%s", WORKING)
            return
        phones = await number_rows.number_phones()
        if not phones:
            return
        asked = await _look_up_lids(gateway, phones[:MAX_LOOKUPS_PER_START], sleep)
        rekeyed = await number_rows.rekey_numbers(asked.lids, asked.failed)
    except Exception as error:  # anything at all: a failed clean-up must never stop replies
        log.warning("whatsapp_startup_rekey_failed error_type=%s", type(error).__name__)
        return
    counts = rekeyed["counts"]
    # WARNING, as the service's other lines, so it shows: uvicorn sets up no INFO handler.
    log.warning("whatsapp_startup_rekey %s", " ".join(f"{n}={counts.get(n, 0)}" for n in COUNTED))
    if rekeyed["flagged"]:
        alerts.send(flagged_alert(rekeyed["flagged"]))


def flagged_alert(flagged: Sequence[FlaggedRowJson]) -> str:
    """The admin's one alert about rows the clean-up left in place: Yosan ids only."""
    pairs = "; ".join(f"{row['user_id']} -> {row['blocking_user_id']}" for row in flagged)
    return (
        f"Yosan's WhatsApp clean-up left {len(flagged)} old WhatsApp row(s) in place: each "
        "one's number now belongs to another account, perhaps the same person's second "
        f"account. Reconcile by hand (docs/deploy.md, WhatsApp). Yosan ids, row -> other: {pairs}"
    )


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


async def _look_up_lids(gateway: Gateway, phones: Sequence[str], sleep: Sleep) -> Lookups:
    """Each number's LID, a few seconds apart. A number WAHA failed on, or answered with
    anything but a LID or "none", is reported failed, and its row waits for the next start."""
    asked = Lookups()
    for index, phone in enumerate(phones):
        if index:
            await sleep(SECONDS_BETWEEN_LOOKUPS)
        try:
            asked.lids[phone] = await gateway.lid_for_phone(phone)
        except (httpx.HTTPError, UnreadableLookupError):
            asked.failed.append(phone)
    return asked
