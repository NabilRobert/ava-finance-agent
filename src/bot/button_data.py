"""What each button carries, as aiogram CallbackData: packed where a button is made,
matched with `.filter()` in the router, and handed to the handler parsed and typed.

The prefixes and field orders are the strings the bot sent before these classes, so
buttons already in people's chats keep working. Two old shapes have their own class: the
✏️ button from before yen (no currency) and the agreement without an invite. Draft ids
are packed as 32 hex digits now; a button sent with the dashed form still parses.

Telegram allows 64 bytes of data per button; tests/bot/test_button_data.py packs each kind
with its longest real values.
"""

import uuid
from typing import Literal

from aiogram.filters.callback_data import CallbackData

from ava.parsing.amount import Currency
from ava.parsing.plan_questions import PlanTopic


class SaveDraft(CallbackData, prefix="save"):
    draft_id: uuid.UUID


class PickAmount(CallbackData, prefix="pick"):
    """One of the amounts the message could mean, when it was ambiguous."""

    draft_id: uuid.UUID
    amount: int


class EditAmount(CallbackData, prefix="edit"):
    draft_id: uuid.UUID
    currency: Currency


class EditRupiahAmount(CallbackData, prefix="edit"):
    """✏️ as sent before yen (D39): no currency, and the draft was rupiah."""

    draft_id: uuid.UUID


class RenameDraft(CallbackData, prefix="name"):
    """Change the draft's name: the bot then waits for the new one, as ✏️ does for an amount."""

    draft_id: uuid.UUID


class ShowCategories(CallbackData, prefix="cats"):
    draft_id: uuid.UUID
    direction: str  # spending or income: which categories to offer


class PickCategory(CallbackData, prefix="cat"):
    draft_id: uuid.UUID
    category: str


class PickOwnCategory(CallbackData, prefix="ocat"):
    """One of the person's own categories (D60). Its name can be longer than a button
    carries, so it's the place in the list the bot kept for this draft (BotContext)."""

    draft_id: uuid.UUID
    index: int


class NewCategory(CallbackData, prefix="ncat"):
    """➕ Kategori baru: the bot then waits for the new category's name."""

    draft_id: uuid.UUID
    direction: str


class DropDraft(CallbackData, prefix="drop"):
    draft_id: uuid.UUID


class RateAnswer(CallbackData, prefix="rate"):
    """A thumbs up or down under an answer (A7); the request id is the answer's."""

    request_id: uuid.UUID
    rating: Literal["up", "down"]


class QuickAsk(CallbackData, prefix="quick"):
    """A quick question under an answer (D125): asked as typed, in the person's language."""

    kind: Literal["this_month", "left", "by_category"]


class DeleteAnswer(CallbackData, prefix="delete"):
    answer: Literal["yes", "no"]


class AcceptTerms(CallbackData, prefix="terms"):
    answer: Literal["yes"]
    version: int


class AcceptTermsToJoin(CallbackData, prefix="terms"):
    """Accepting the agreement after opening an invite link (D23): the invite rides along."""

    answer: Literal["yes"]
    version: int
    invite_token: str


class DeclineTerms(CallbackData, prefix="terms"):
    answer: Literal["no"]


class SetupStep(CallbackData, prefix="setup"):
    """The first setup's answers so far (D43), as setup.py joins them: "ja|JPY|2100"."""

    answers: str


class UseUsername(CallbackData, prefix="uname"):
    """The suggested Yosan username under the question (D144): set only while they have none."""

    name: str  # at most 20 characters (ava/people/usernames.py: MAX_LENGTH)


class PickPlanTopic(CallbackData, prefix="ptopic"):
    """One of the plan menu's topics (D147): its general answer, counted as picked."""

    topic: PlanTopic
