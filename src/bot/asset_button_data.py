"""What the asset buttons carry back (D51, D55), as aiogram CallbackData. Telegram allows
64 bytes, so a button names a draft by its id and anything longer (the message waiting for
"spending or holding?", the holdings to pick from) waits in BotContext under a short token.
"""

import uuid

from aiogram.filters.callback_data import CallbackData


class SwitchAssets(CallbackData, prefix="aon"):
    """Switch assets on under the notice version shown, or say not now."""

    is_on: bool
    notice_version: int


class SaveHolding(CallbackData, prefix="hsave"):
    draft_id: uuid.UUID


class ShowKinds(CallbackData, prefix="hkinds"):
    draft_id: uuid.UUID


class PickKind(CallbackData, prefix="hkind"):
    draft_id: uuid.UUID
    kind: str


class PickHolding(CallbackData, prefix="hwhich"):
    """Which of the holdings with this name the draft updates; `index` into the list kept."""

    draft_id: uuid.UUID
    index: int


class DropHolding(CallbackData, prefix="hdrop"):
    draft_id: uuid.UUID


class SpendOrHold(CallbackData, prefix="soh"):
    """Spending, or a holding? For "beli emas 2jt"; the message waits under `token`."""

    token: str
    is_holding: bool
