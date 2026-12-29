"""What the WhatsApp service remembers between messages, in memory (D69).

WhatsApp replies carry no button data, so "ya" means "the newest draft", an entry's or a
holding's (asset_state.py): a new one replaces and names it (D116). A restart drops the link.

Also kept: the chats just asked "Reply YA" to connect, so their "ya" connects rather than
saves, and those whose code Ava still holds; the chats just shown the agreement, with its
version and language, so their "setuju" or "ya" accepts what they saw (D89); the people just
asked whether to delete everything; a report being written, step by step (D98); a draft
being edited after "ubah" (D109); the first setup's open question after "setuju" (D110); the
chats shown the newcomer guide and when, so a stranger's next messages get a short reminder
(D110); the message ids already answered, so WAHA sending a message twice gets one reply;
and a lock per person, so one chat's messages are handled one at a time.
Every dict is bounded (`keep_newest`); a lock is kept only while a message uses it.
"""

import asyncio
import time
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Final, Literal

from ava.metadata.vocabulary import EntryDirection
from ava.parsing.amount import Currency
from ava.whatsapp.connect import CONNECT_CODE_LIFETIME
from ava_client.reports import ReportKindName
from bot.language import Language
from bot.people import keep_newest
from bot.plan_follow_ups import PlanCount
from bot.plan_memory import PlanMemory
from bot.waiting_photos import WaitingPhotos
from whatsapp.asset_state import AssetMemory, OpenHolding
from whatsapp.not_me_questions import NotMeQuestions
from whatsapp.plan_state import ProofMemory, SignUpMemory
from whatsapp.rating_line import RatingInvitations
from whatsapp.recent_answers import RecentAnswers

MAX_PEOPLE: Final = 2000
MAX_SEEN_MESSAGES: Final = 5000
DELETE_QUESTION_SECONDS: Final = 5 * 60  # as long as a connect code lives
# A report's questions (D98) stay open 10 minutes: time to type a few sentences.
REPORT_QUESTION_SECONDS: Final = 10 * 60
# An edit after "ubah" (D109) stays open 10 minutes too: long enough to fix a draft, short
# enough that tomorrow's "kopi 35rb" is an entry, not an edit of a forgotten draft.
EDIT_QUESTION_SECONDS: Final = 10 * 60


@dataclass(frozen=True)
class Photo:
    """Where a draft's photo is, so it's fetched from WAHA only when the draft is saved."""

    chat_id: str
    message_id: str


@dataclass(frozen=True)
class OpenDraft:
    draft_id: str
    card: str  # the card's plain text: "Not saved" keeps it in view
    amount_choices: tuple[int, ...] = ()  # set while Yosan asks which amount was meant
    photo: Photo | None = None
    choices_text: str = ""  # "Reply with its number:" and the amounts, as sent
    # Set from Ava's draft by drafts._open_draft, the one place an OpenDraft is made.
    currency: Currency = Currency.IDR  # the draft's currency: an edited amount is read in it (D109)
    direction: EntryDirection = EntryDirection.SPENDING  # a new category's side
    category_choices: tuple[str, ...] = ()  # the categories it may go in, as "ubah" lists them
    name: str = ""  # the entry's name, for the line when a new draft replaces it (D116)
    amount_minor: int | None = None  # None while it waits for an amount to be picked


@dataclass(frozen=True)
class AgreementShown:
    """The summary a chat was shown: "setuju" accepts this agreement version and this
    version of WhatsApp's clauses (D90), in this language."""

    version: int
    terms_version: int
    language: Language
    is_terms_only: bool = False  # only WhatsApp's clauses were shown: the agreement was in hand


ReportStep = Literal["kind", "text", "confirm"]
"""What a report question waits for: 1 or 2, the text, or "ya" to send."""


@dataclass(frozen=True)
class ReportQuestion:
    """A report being written in the chat (D98), and when its question was asked."""

    step: ReportStep
    asked_at: float
    kind: ReportKindName | None = None  # None until 1 or 2 is picked
    text: str | None = None  # None until the text is written


@dataclass(frozen=True)
class DraftEditing:
    """A draft being edited after "ubah" (D109): the next message changes it."""

    draft_id: str  # the open draft it edits; a newer draft, or none, ends the edit
    asked_at: float
    categories: tuple[str, ...]  # the numbered list as shown: "3 2" is the second
    # After an edit is applied, only a numbered edit or a bare amount still edits, so a
    # second quick fix lands while a new entry ("bensin 50rb") is read as one.
    is_follow_up: bool = False
    offered_category: str | None = None  # a new category's name waiting for "ya"; None: none


# The first setup's questions (D43 on WhatsApp) stay open 10 minutes, as a report's: after
# that, a "2" is read as any message, and the answers already given stay saved.
SETUP_QUESTION_SECONDS: Final = 10 * 60


@dataclass(frozen=True)
class SetupQuestion:
    """The first setup open in a new chat account, or a later change of its answers by the
    settings word (D113), and the answers given so far."""

    asked_at: float
    language: Language  # the questions' language: the agreement's, then the one chosen
    choices: tuple[str, ...] = ()  # bot/setup.py's order: language, currency, time zone
    current: tuple[str, ...] = ()  # a settings change's values before it; () in the first setup
    kept: tuple[int, ...] = ()  # the settings steps "lewati" kept, which aren't sent to Ava


@dataclass
class PersonTurn:
    """One person's lock, and how many of their messages hold it or wait for it."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # Counted before the wait starts, so a lock just released to a waiter isn't dropped:
    # a new lock then would let that person's next message run beside the waiter.
    users: int = 0


@dataclass
class ChatState:
    clock: Callable[[], float] = time.monotonic
    drafts: dict[str, OpenDraft] = field(default_factory=dict[str, OpenDraft])
    asked_to_connect: dict[str, float] = field(default_factory=dict[str, float])
    # Chats whose code Ava holds until "ya" finishes it or it runs out. Unlike the question
    # above, a message in between doesn't close it: the guide then says "ya" (bug hunt 112).
    claims_held: dict[str, float] = field(default_factory=dict[str, float])
    agreement_shown: dict[str, AgreementShown] = field(default_factory=dict[str, AgreementShown])
    asked_to_delete: dict[str, float] = field(default_factory=dict[str, float])
    seen: dict[str, None] = field(default_factory=dict[str, None])
    # People told of a password change or a web sign-in, whose "bukan saya" is still open.
    not_me: NotMeQuestions = field(default_factory=NotMeQuestions)
    answers: RecentAnswers = field(default_factory=RecentAnswers)  # what 👍 or 👎 rates
    invitations: RatingInvitations = field(default_factory=RatingInvitations)  # the line (D128)
    reporting: dict[str, ReportQuestion] = field(default_factory=dict[str, ReportQuestion])
    editing: dict[str, DraftEditing] = field(default_factory=dict[str, DraftEditing])
    # A photo whose caption was only an amount, with its wait's draft id, until that amount
    # is named (D112, bot/waiting_photos.py).
    waiting_photos: WaitingPhotos[Photo] = field(default_factory=WaitingPhotos[Photo])
    # When Yosan last asked each person what a bare amount was for (D112, name_wait.py).
    names_asked: dict[str, float] = field(default_factory=dict[str, float])
    assets: AssetMemory = field(default_factory=AssetMemory)  # holding drafts (D119)
    proofs: ProofMemory = field(default_factory=ProofMemory)  # a plan's proof photos (D133)
    sign_ups: SignUpMemory = field(default_factory=SignUpMemory)  # by chat id (D148)
    plan_answers: PlanMemory = field(default_factory=PlanMemory)  # the last one's topic (R22)
    # Plan counts held until the reply is sent (webhook.py), so Ava is never waited on first.
    plan_counts: list[PlanCount] = field(default_factory=list[PlanCount])

    def keep_draft(self, user_id: str, draft: OpenDraft) -> None:
        self.assets.holdings.pop(user_id, None)
        keep_newest(self.drafts, user_id, draft, MAX_PEOPLE)

    def keep_holding(self, user_id: str, holding: OpenHolding) -> None:
        self.take_draft(user_id)
        keep_newest(self.assets.holdings, user_id, holding, MAX_PEOPLE)

    def newest_draft(self, user_id: str) -> OpenDraft | OpenHolding | None:
        """The one draft "ya" saves: an entry's or a holding's; None with neither open."""
        return self.drafts.get(user_id) or self.assets.holdings.get(user_id)

    def take_draft(self, user_id: str) -> OpenDraft | None:
        return self.drafts.pop(user_id, None)

    def ask_to_connect(self, whatsapp_id: str) -> None:
        keep_newest(self.asked_to_connect, whatsapp_id, self.clock(), MAX_PEOPLE)

    def is_asked_to_connect(self, whatsapp_id: str) -> bool:
        asked_at = self.asked_to_connect.get(whatsapp_id)
        lifetime = CONNECT_CODE_LIFETIME.total_seconds()
        return asked_at is not None and self.clock() - asked_at < lifetime

    def forget_connect(self, whatsapp_id: str) -> None:
        self.asked_to_connect.pop(whatsapp_id, None)

    def hold_claim(self, whatsapp_id: str) -> None:
        keep_newest(self.claims_held, whatsapp_id, self.clock(), MAX_PEOPLE)

    def is_claim_held(self, whatsapp_id: str) -> bool:
        held_at = self.claims_held.get(whatsapp_id)
        lifetime = CONNECT_CODE_LIFETIME.total_seconds()
        return held_at is not None and self.clock() - held_at < lifetime

    def drop_claim(self, whatsapp_id: str) -> None:
        self.claims_held.pop(whatsapp_id, None)

    def show_agreement(self, whatsapp_id: str, shown: AgreementShown) -> None:
        keep_newest(self.agreement_shown, whatsapp_id, shown, MAX_PEOPLE)

    def take_agreement(self, whatsapp_id: str) -> AgreementShown | None:
        return self.agreement_shown.pop(whatsapp_id, None)

    def ask_to_delete(self, user_id: str) -> None:
        keep_newest(self.asked_to_delete, user_id, self.clock(), MAX_PEOPLE)

    def take_delete_question(self, user_id: str) -> bool:
        """Whether this person was just asked; the question closes either way."""
        asked_at = self.asked_to_delete.pop(user_id, None)
        return asked_at is not None and self.clock() - asked_at < DELETE_QUESTION_SECONDS

    def ask_report(self, user_id: str, question: ReportQuestion) -> None:
        keep_newest(self.reporting, user_id, question, MAX_PEOPLE)

    def take_report_question(self, user_id: str) -> ReportQuestion | None:
        """The report question this person was asked in the last 10 minutes; it closes
        either way, and the step that answers it asks the next one."""
        question = self.reporting.pop(user_id, None)
        if question is None or self.clock() - question.asked_at >= REPORT_QUESTION_SECONDS:
            return None
        return question

    def ask_edit(self, user_id: str, editing: DraftEditing) -> None:
        keep_newest(self.editing, user_id, editing, MAX_PEOPLE)

    def editing_of(self, user_id: str) -> DraftEditing | None:
        """The edit open on this person's open draft; None when there is none, it ran out,
        or the draft it was for has been saved, dropped or replaced since."""
        editing = self.editing.get(user_id)
        open_draft = self.drafts.get(user_id)
        if editing is None or open_draft is None or open_draft.draft_id != editing.draft_id:
            return None
        if self.clock() - editing.asked_at >= EDIT_QUESTION_SECONDS:
            return None
        return editing

    def forget_edit(self, user_id: str) -> None:
        self.editing.pop(user_id, None)

    def is_seen(self, message_id: str) -> bool:
        return message_id in self.seen

    def mark_seen(self, message_id: str) -> None:
        keep_newest(self.seen, message_id, None, MAX_SEEN_MESSAGES)

    def forget_seen(self, message_id: str) -> None:
        """Handling failed: WAHA sends the message again, and that copy is answered."""
        self.seen.pop(message_id, None)

    # One lock per person (by WhatsApp id), so two messages from one chat never interleave:
    # a "batal" arriving while an edit awaits Ava would otherwise be undone by it. A lock
    # lives only while a message holds or waits for it, which bounds the dict by the
    # messages in flight and never drops a lock in use (keep_newest could).
    turns: dict[str, PersonTurn] = field(default_factory=dict[str, PersonTurn])

    @asynccontextmanager
    async def one_at_a_time(self, whatsapp_id: str) -> AsyncGenerator[None]:
        """Holds this person's lock: their other messages wait until this one is done."""
        turn = self.turns.setdefault(whatsapp_id, PersonTurn())
        turn.users += 1
        try:
            async with turn.lock:
                yield
        finally:
            turn.users -= 1
            if turn.users == 0:
                del self.turns[whatsapp_id]

    # The first setup (D43 on WhatsApp), by user id, while one of its questions is open.
    # A restart forgets it, and the person goes on with what was saved and the defaults.
    setting_up: dict[str, SetupQuestion] = field(default_factory=dict[str, SetupQuestion])

    def ask_setup(self, user_id: str, question: SetupQuestion) -> None:
        keep_newest(self.setting_up, user_id, question, MAX_PEOPLE)

    def setup_of(self, user_id: str) -> SetupQuestion | None:
        """The setup question this person was asked in the last 10 minutes; None when none
        is open, or it ran out, which also forgets it."""
        question = self.setting_up.get(user_id)
        if question is None:
            return None
        if self.clock() - question.asked_at >= SETUP_QUESTION_SECONDS:
            self.forget_setup(user_id)
            return None
        return question

    def forget_setup(self, user_id: str) -> None:
        self.setting_up.pop(user_id, None)

    # The chats shown the newcomer guide, and when (newcomer_guide.py).
    guided: dict[str, float] = field(default_factory=dict[str, float])

    def mark_guided(self, whatsapp_id: str) -> None:
        keep_newest(self.guided, whatsapp_id, self.clock(), MAX_PEOPLE)

    def seconds_since_guided(self, whatsapp_id: str) -> float | None:
        """None: this chat hasn't been shown the guide since the service started."""
        guided_at = self.guided.get(whatsapp_id)
        return None if guided_at is None else self.clock() - guided_at

    def agreement_shown_to(self, whatsapp_id: str) -> AgreementShown | None:
        """What this chat was shown, still waiting for "setuju"; None: nothing is waiting.
        Unlike take_agreement it leaves it there, so "setuju" still accepts it."""
        return self.agreement_shown.get(whatsapp_id)
