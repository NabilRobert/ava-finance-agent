"""Receipt photos whose caption was only an amount, kept until the amount is named (D112).

Shared by both bots: Telegram keeps a file id, WhatsApp a WAHA message. Each photo is kept
for its person with the draft id of the wait Ava answered with (`needs_name`). Naming the
amount finishes that same draft, so the photo moves only to a shown draft with that id: a
wait that was replaced, cancelled on another channel or ran out never hands its photo to a
different amount (bug hunt 117). A photo older than Ava's wait is dropped too.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final, Literal

# Ava's draft statuses the bots act on (ava/api/draft_models.py). A shown draft has a card.
type ShownStatus = Literal["draft", "choose_amount"]
SHOWN_STATUSES: Final[frozenset[ShownStatus]] = frozenset({"draft", "choose_amount"})
NAME_WAIT_SECONDS: Final = 10 * 60  # Ava keeps a wait this long (entries/name_wait.py)
MAX_WAITING_PHOTOS: Final = 200  # people with a photo waiting at once; the oldest go first


def is_shown(draft: Mapping[str, object]) -> bool:
    return draft.get("status") in SHOWN_STATUSES


@dataclass(frozen=True)
class WaitingPhoto[Photo]:
    draft_id: str
    photo: Photo
    kept_at: float  # seconds on the bot's own clock


@dataclass
class WaitingPhotos[Photo]:
    """At most one waiting photo per person, newest kept, bounded in number and time."""

    kept: dict[str, WaitingPhoto[Photo]] = field(default_factory=dict[str, WaitingPhoto[Photo]])

    def keep(self, user_id: str, wait: Mapping[str, object], photo: Photo, now: float) -> None:
        """Keeps the photo with Ava's `needs_name` answer's draft id, replacing any older one.
        With no id to match it by, none is kept: better no photo than the wrong amount's."""
        self.kept.pop(user_id, None)  # an older wait was replaced
        draft_id = wait.get("draft_id")
        if not isinstance(draft_id, str):
            return
        self.kept[user_id] = WaitingPhoto(draft_id, photo, now)
        while len(self.kept) > MAX_WAITING_PHOTOS:
            self.kept.pop(next(iter(self.kept)))

    def drop(self, user_id: str) -> None:
        self.kept.pop(user_id, None)

    def take_for(self, user_id: str, draft: Mapping[str, object], now: float) -> Photo | None:
        """The photo for this shown draft when it is the named wait, within the wait's time;
        None otherwise. Any shown draft ends the person's wait in Ava, so the photo goes
        either way."""
        return _photo_for(self.kept.pop(user_id, None), draft, now)

    def holds_for(self, user_id: str, draft: Mapping[str, object], now: float) -> bool:
        """Whether take_for would hand this draft a photo, leaving it kept."""
        return _photo_for(self.kept.get(user_id), draft, now) is not None


def _photo_for[Photo](
    waiting: WaitingPhoto[Photo] | None, draft: Mapping[str, object], now: float
) -> Photo | None:
    """The kept photo when it waits for this draft and its wait hasn't run out; else None.
    `waiting` None: the person has no photo kept."""
    if waiting is None or str(draft.get("draft_id")) != waiting.draft_id:
        return None
    if now - waiting.kept_at >= NAME_WAIT_SECONDS:
        return None
    return waiting.photo
