"""The other names a time zone choice answers to in the WhatsApp setup (bug hunt 115).

The list shows "WIB (Jakarta)", and the setup already reads the code or the city in the
person's language. People also name a zone by its offset ("GMT+7", "UTC +9", "+7") or its city in
Latin letters ("Tokyo" from someone writing Japanese). Both come from Ava's own zones
(`ava/people/setup.py: TIME_ZONES`), so a zone added there is read here too: the city is the
IANA name's last part, and the offset is what `zoneinfo` gives for that zone now.

An offset two choices share (UTC+9 is both WIT and JST) is asked again, never guessed, as a
label under another one's number is (first_setup.py: _read_label); so is one none of them has
("GMT-5"), rather than read as an entry for its digits.
"""

import re
import unicodedata
from datetime import datetime
from typing import Final, Literal
from zoneinfo import ZoneInfo

from ava.people.setup import TIME_ZONES

# "GMT+7", "utc-3", "GMT+07:00": a sign and whole hours, after spaces are taken out.
# "GMT+7", "UTC +9:00" or a bare "+7": the sign is what tells an offset from an amount.
OFFSET: Final = re.compile(r"(?:gmt|utc)?([+-])(\d{1,2})(?::?00)?")
SECONDS_PER_HOUR: Final = 3600

# Where the typed name sits on the list; "shared" when it names two choices; "unlisted" for
# an offset none of the choices has ("GMT-5"); None when it names no zone at all.
ZonePosition = int | Literal["shared", "unlisted"] | None


def zone_position(typed: str, codes: tuple[str, ...], now: datetime) -> ZonePosition:
    """The place on the list (counted from 1) of the zone `typed` names by offset or city."""
    squeezed = "".join(unicodedata.normalize("NFKC", typed).casefold().split())
    positions = [
        position
        for position, code in enumerate(codes, start=1)
        if _names_zone(squeezed, TIME_ZONES[code], now)
    ]
    if not positions:
        return "unlisted" if codes and OFFSET.fullmatch(squeezed) else None
    return positions[0] if len(positions) == 1 else "shared"


def _names_zone(squeezed: str, iana_zone: str, now: datetime) -> bool:
    offset = OFFSET.fullmatch(squeezed)
    if offset is None:
        return squeezed == _latin_city(iana_zone)
    hours = int(offset[2]) * (-1 if offset[1] == "-" else 1)
    return hours * SECONDS_PER_HOUR == _offset_seconds(iana_zone, now)


def _latin_city(iana_zone: str) -> str:
    """ "Asia/Jakarta" -> "jakarta", as the squeezed text is compared."""
    return iana_zone.rpartition("/")[2].replace("_", "").casefold()


def _offset_seconds(iana_zone: str, now: datetime) -> float:
    offset = now.astimezone(ZoneInfo(iana_zone)).utcoffset()
    assert offset is not None  # a time converted into a zone always has its offset
    return offset.total_seconds()
