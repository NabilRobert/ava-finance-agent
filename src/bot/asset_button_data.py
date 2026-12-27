"""What the asset buttons carry back (D51, D55), as aiogram CallbackData. Telegram allows
64 bytes, so a button names a draft by its id and anything longer (the message waiting for
"spending or holding?", the holdings or own kinds to pick from) waits in BotContext under a
short token or the draft's id.
"""

import uuid
from enum import StrEnum

from aiogram.filters.callback_data import CallbackData


class SwitchAssets(CallbackData, prefix="aon"):
    """Switch assets on under the notice version shown, or say not now."""

    is_on: bool
    notice_version: int


class SwitchForHolding(CallbackData, prefix="aonfor"):
    """The switch under the notice shown for a holding (D119): on goes on with the message
    waiting under `token`, not now saves nothing."""

    is_on: bool
    notice_version: int
    token: str


class SaveHolding(CallbackData, prefix="hsave"):
    draft_id: uuid.UUID


class ShowKinds(CallbackData, prefix="hkinds"):
    """🏷️: the kinds to pick from, the person's own of the draft's `side` among them (D61)."""

    draft_id: uuid.UUID
    side: str


class PickKind(CallbackData, prefix="hkind"):
    draft_id: uuid.UUID
    kind: str


class PickOwnKind(CallbackData, prefix="hokind"):
    """One of the person's own kinds (D61): its place in the list kept for this draft
    (BotContext.kind_choices), as a kind id and name are longer than a button carries."""

    draft_id: uuid.UUID
    index: int


class NewKind(CallbackData, prefix="hnkind"):
    """➕ Jenis baru: the bot then waits for the new kind's name, for the draft's side."""

    draft_id: uuid.UUID
    side: str


class PickHolding(CallbackData, prefix="hwhich"):
    """Which of the holdings with this name the draft updates; `index` into the list kept."""

    draft_id: uuid.UUID
    index: int


class DescribeHolding(CallbackData, prefix="hdesc"):
    """✏️ Keterangan (A6): the bot then waits for the draft's description."""

    draft_id: uuid.UUID


class DropHolding(CallbackData, prefix="hdrop"):
    draft_id: uuid.UUID


class SpendOrHold(CallbackData, prefix="soh"):
    """Spending, or a holding? For "beli emas 2jt"; the message waits under `token`."""

    token: str
    is_holding: bool


class OffStep(StrEnum):
    """Where someone is in switching assets off (D57's five steps)."""

    ASK = "ask"  # /aset's switch-off button: keep or delete?
    KEEP = "keep"  # off, holdings kept; also the safe default at every step
    DELETE = "delete"  # step 1: the explanation with their own numbers
    CONTINUE = "continue"  # step 2: the warning
    SURE = "sure"  # step 3: type the word
    UNDO = "undo"  # steps 4 and 5


class SwitchOff(CallbackData, prefix="hoff"):
    step: OffStep
