"""What the Google Sheet's buttons carry back (A6a), as aiogram CallbackData. Telegram allows
64 bytes, so the pasted link a 🔁 re-checks waits in the bot's state for the person
(bot/sheet_steps.py), not on the button.
"""

from enum import StrEnum

from aiogram.filters.callback_data import CallbackData


class Step(StrEnum):
    """A question's two steps: asked, then answered yes or no."""

    ASK = "ask"
    YES = "yes"
    NO = "no"


class SwitchSheet(CallbackData, prefix="shon"):
    """Agree to the sheet notice shown (that version), or say not now."""

    is_on: bool
    notice_version: int


class WalkTo(CallbackData, prefix="shwalk"):
    """Mulai or ✅ Sudah in the connect walkthrough: the step to show next (1 to 4)."""

    step: int


class RecheckLink(CallbackData, prefix="shchk"):
    """🔁 on a refusal: the same link checked again."""


class RetrySheet(CallbackData, prefix="shrty"):
    """🔁 on a lost sheet: shared again, so one write now."""


class RefreshSheet(CallbackData, prefix="shref"):
    """🔄 Perbarui sekarang."""


class SheetLanguage(CallbackData, prefix="shlang"):
    """🌐 Bahasa sheet: the choices (`language` empty), then the one picked."""

    language: str = ""


class ReplaceSheet(CallbackData, prefix="shrep"):
    step: Step


class DisconnectSheet(CallbackData, prefix="shoff"):
    step: Step


class EntriesOn(CallbackData, prefix="shcaton"):
    """📒 Nyalakan tab Catatan: its notice (`step` ask), then Nyalakan under the version shown
    (yes) or Nanti saja (no)."""

    step: Step
    notice_version: int = 0


class EntriesOff(CallbackData, prefix="shcatoff"):
    """📒 Matikan tab Catatan: off at once, as on the web; what's written stays."""
