"""Every kind of notice the bell can hold, and the values each one carries (D142).

The web words each kind in id, en and ja from these values, so a row never stores a
sentence. To add a kind: add a member here, its values to KindValues' docstring list, and
its words to the web's bell texts. The database doesn't check the kind (bell_tables.py), so
no migration is needed.
"""

from collections.abc import Mapping
from enum import StrEnum

# A value a notice's words are filled with. Dates go in as ISO text ("2027-01-31") and
# amounts as whole rupiah or yen (D39), so the web formats them in the reader's language.
type NoticeValue = str | int | bool | None
type NoticeValues = Mapping[str, NoticeValue]  # read only here; stored as a JSON object


class NoticeKind(StrEnum):
    """What a notice tells. Values each kind carries are listed beside it."""

    # D141, payments (WhatsApp session): {"request_id", "plan", "months", "starts_by",
    # "active_until"}; rejected adds {"reason"}. Rejected and undone add {"deleted_on"} while the
    # account is frozen for not paying (D160).
    PAYMENT_APPROVED = "payment_approved"
    PAYMENT_REJECTED = "payment_rejected"
    PAYMENT_UNDONE = "payment_undone"
    # D146: {"request_id", "plan", "months", "returned_on"}, the day on the admin's calendar.
    PAYMENT_RETURNED = "payment_returned"
    # D141, to the admin's own bell: {"request_id", "tag", "months", "amount_minor", "currency"}.
    PROOF_WAITING = "proof_waiting"
    # D137, plan reminders (sign-up session): {"plan", "ends_on"}.
    PLAN_ENDS_SOON = "plan_ends_soon"
    PLAN_ENDS_TODAY = "plan_ends_today"
    # D160, from the plan reminders of the same names: {"plan", "ends_on", "frozen_on",
    # "deleted_on"}.
    PLAN_EXTRA_DAY = "plan_extra_day"
    PLAN_FREEZES_TOMORROW = "plan_freezes_tomorrow"
    PLAN_DELETION_SOON = "plan_deletion_soon"
    # D160: {"plan", "ends_on"}, the last paid day; they can record again.
    PLAN_STARTED = "plan_started"
    PLAN_ACTIVE_AGAIN = "plan_active_again"
