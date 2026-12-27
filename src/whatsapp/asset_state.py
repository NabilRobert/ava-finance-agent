"""What the WhatsApp chat remembers about assets (D119), in memory like the rest of
chat_state.py: the newest holding draft, the question Yosan just asked, and each person's
own kinds as last fetched.

An entry's draft and a holding's never stay open together: "ya" means the newest one, so
keeping either forgets the other (chat_state.py: keep_draft, keep_holding).
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

from bot.known_kinds import KnownKinds
from bot.people import keep_newest

MAX_PEOPLE: Final = 2000
# As long as a report's questions: after that "1" or "ya" is read as any message.
ASSET_QUESTION_SECONDS: Final = 10 * 60


@dataclass(frozen=True)
class OpenHolding:
    """The holding draft that "ya", "ubah" and "batal" act on."""

    draft_id: str
    side: str
    name: str
    amount: str | None  # as the card shows it ("10 g"); None while it waits to be typed
    card: str  # the card as sent, without the words under it
    is_missing_kind: bool = False
    # The holdings with this name, while Yosan asks which one it updates; () otherwise.
    holding_ids: tuple[str, ...] = ()
    choices_text: str = ""  # that question as sent


@dataclass(frozen=True)
class KindChoice:
    """One kind on the numbered list: Yosan's, or one of the person's own."""

    label: str
    kind: str | None  # a fixed kind; None for one of their own
    own_kind_id: str | None  # None for a fixed kind


@dataclass(frozen=True)
class SwitchOnQuestion:
    """The notice was shown: "ya" switches assets on under this version of it."""

    notice_version: int
    holding_text: str | None = None  # the holding to go on with once on; None: none


@dataclass(frozen=True)
class SpendOrHoldQuestion:
    """ "beli emas 2jt", or savings while assets are off: 1 spending, 2 something they own."""

    text: str


@dataclass(frozen=True)
class ChangeQuestion:
    """What to change on the open holding, or the kind it still misses."""

    draft_id: str
    kinds: tuple[KindChoice, ...]  # the numbered list as shown
    is_kind_only: bool = False  # the card misses its kind: a bare number picks it
    offered_kind: str | None = None  # a new kind's name waiting for "ya"; None: none


class OffStep(StrEnum):
    """Where someone is in switching assets off (holding_deletion.py)."""

    KEEP_OR_DELETE = "keep_or_delete"
    EXPLAINED = "explained"  # "ya" goes on to the warning
    TYPE_WORD = "type_word"  # only the typed word deletes


@dataclass(frozen=True)
class SwitchOffQuestion:
    step: OffStep


@dataclass(frozen=True)
class DisconnectSheetQuestion:
    """ "sheet mati" was sent: "ya" disconnects the Google Sheet (sheet.py, D120)."""


type AssetQuestion = (
    SwitchOnQuestion
    | SpendOrHoldQuestion
    | ChangeQuestion
    | SwitchOffQuestion
    | DisconnectSheetQuestion
)


@dataclass(frozen=True)
class AskedQuestion:
    question: AssetQuestion
    asked_at: float


@dataclass
class AssetMemory:
    holdings: dict[str, OpenHolding] = field(default_factory=dict[str, OpenHolding])
    questions: dict[str, AskedQuestion] = field(default_factory=dict[str, AskedQuestion])
    own_kinds: dict[str, KnownKinds] = field(default_factory=dict[str, KnownKinds])

    def ask(self, user_id: str, question: AssetQuestion, now: float) -> None:
        keep_newest(self.questions, user_id, AskedQuestion(question, now), MAX_PEOPLE)

    def question_of(self, user_id: str, now: float) -> AskedQuestion | None:
        """The question asked in the last 10 minutes. A change's question goes with its
        draft: once that is saved, dropped or replaced, it is no question any more."""
        asked = self.questions.get(user_id)
        if asked is None or now - asked.asked_at >= ASSET_QUESTION_SECONDS:
            return None
        if isinstance(asked.question, ChangeQuestion):
            open_holding = self.holdings.get(user_id)
            if open_holding is None or open_holding.draft_id != asked.question.draft_id:
                return None
        return asked

    def forget_question(self, user_id: str) -> None:
        """Another step answered this message, so what was asked before is no question now."""
        self.questions.pop(user_id, None)

    def close(self, user_id: str, asked: AskedQuestion) -> None:
        """Forgets this question, unless its answer asked another one."""
        if self.questions.get(user_id) is asked:
            del self.questions[user_id]
