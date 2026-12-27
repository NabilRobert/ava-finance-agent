"""A person's own asset kinds (D61) as the bot last fetched them, to read their names in a
message before asking Yosan for a draft (bot/holding_answers.py, `read_as_holding`).

The bot reads a message locally first, so a message that is no holding costs no call to
Yosan. A custom kind's name ("saham") is a holding word only for its owner, so the bot
needs their names; fetching them for every message would add a call to each entry. They
are kept for a few minutes instead: a kind made on the web is read in messages once they
are fetched again, and one made through the bot at once (it drops the kept copy).
"""

from dataclasses import dataclass
from typing import Final

from ava.parsing.holdings import OwnKinds

FRESH_FOR_SECONDS: Final = 300.0
MAX_KEPT_PEOPLE: Final = 1000  # the oldest go first, like the bot's other kept lists


@dataclass(frozen=True)
class KnownKinds:
    fetched_at: float  # time.monotonic() when fetched
    kinds: OwnKinds  # (name, side); empty: no kinds of their own (a refusal is never kept)

    def is_fresh(self, now: float) -> bool:
        return now - self.fetched_at < FRESH_FOR_SECONDS
