"""Time-ordered ids (UUIDv7, RFC 9562) for requests and other rows (I4).

Python 3.12's uuid module has no uuid7, and the generator needs ids for
simulated times, so the time is a parameter. A UUIDv7 starts with the Unix
time in milliseconds, so ids sort by when they were made.
"""

import secrets
import uuid
from datetime import UTC, datetime

UUID_VERSION_7 = 0x7
RFC_9562_VARIANT = 0b10


def uuid7(at: datetime | None = None, random_bits: int | None = None) -> uuid.UUID:
    """Returns a UUIDv7 for the given moment (now if none).

    `random_bits` (74 bits) lets the seeded generator make repeatable ids;
    everything else leaves it out and gets secure randomness.
    """
    moment = at or datetime.now(UTC)
    unix_ms = int(moment.timestamp() * 1000)
    if random_bits is None:
        random_bits = secrets.randbits(74)
    value = unix_ms << 80
    value |= UUID_VERSION_7 << 76
    value |= (random_bits >> 62) << 64  # 12 random bits after the version
    value |= RFC_9562_VARIANT << 62
    value |= random_bits & ((1 << 62) - 1)  # 62 random bits after the variant
    return uuid.UUID(int=value)
