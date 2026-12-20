"""Which of a person's tabs an update sends (design, section 3; sheet 2.1): each pair of tabs
is hashed apart, so a price refresh sends no Catatan write and a new entry no Ringkasan
write. When both changed, it is still one request.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from ava.sheet.google_json import Request
from ava.sheet.render import SheetParts, protect_entries
from ava.sheet.render.view import SheetView
from ava.sheet.restored_tabs import RestoredTabs

type Render = Callable[[SheetView], SheetParts]

# The time on the sheet changes at every run, so the hash is taken of the tabs as drawn at
# this fixed moment: otherwise no write would ever be the same as the last.
HASHED_AT = datetime(2000, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Drawn:
    view: SheetView  # with the tab ids actually used, if one was copied in again
    digest: bytes  # Ringkasan and Aset & Hutang
    entries_digest: bytes | None  # Catatan and Per bulan; None while they are off
    is_new: bool
    are_entries_sent: bool = False  # Catatan and Per bulan were in this write


def tabs_hash(requests: list[Request]) -> bytes:
    canonical = json.dumps(requests, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).digest()


def requests_to_send(
    written: tuple[bytes | None, bytes | None], restored: RestoredTabs, render: Render
) -> tuple[Drawn, list[Request]]:
    """What the tabs look like now, and the requests that differ from the last write's
    hashes (`written`: the first pair's, the Catatan pair's). A tab copied in again is blank
    but for the logo, so its pair is rewritten even when its numbers are the same."""
    view = restored.view
    hashed = render(replace(view, updated_at=HASHED_AT))
    digest = tabs_hash(hashed.holdings)
    entries_digest = None if view.entries is None else tabs_hash(hashed.entries)
    sends_holdings = digest != written[0] or restored.holdings_copied
    sends_entries = view.entries is not None and (
        entries_digest != written[1] or restored.entries_copied
    )
    is_new = sends_holdings or sends_entries
    drawn = Drawn(view, digest, entries_digest, is_new, are_entries_sent=sends_entries)
    if not drawn.is_new:
        return drawn, []
    parts = render(view)
    requests = [parts.locale]
    requests += parts.holdings if sends_holdings else []
    requests += parts.entries if sends_entries else []
    requests += protect_entries(view) if restored.entries_copied else []
    return drawn, requests
