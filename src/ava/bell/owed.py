"""Who an announcement's chat message goes to, and on which chat (D142).

Owed: let in (blocked people are "declined"), has accepted an agreement (any version: on a
launch day that asks everyone to accept again, almost nobody has yet, and they must still
hear of it), not in the deletion grace period, and not frozen. Checked when it is queued and
again when it is sent, so someone frozen or deleting since hears nothing.

One chat per person (D118): Telegram when they have it, otherwise WhatsApp, with their next
reply. Someone with neither chat has the bell only.
"""

from sqlalchemy import ColumnElement, and_, case, exists

from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.people.freezing import not_frozen
from ava.request.gates import not_pending


def is_owed() -> ColumnElement[bool]:
    has_accepted = exists().where(agreement_acceptances.c.user_id == users.c.user_id)
    return and_(
        users.c.approval_status == ApprovalStatus.APPROVED,
        has_accepted,
        not_pending(OwnerKind.USER, users.c.user_id),
        not_frozen(users.c.user_id),
    )


def has_whatsapp() -> ColumnElement[bool]:
    return exists().where(whatsapp_accounts.c.user_id == users.c.user_id)


def chat_channel() -> ColumnElement[str | None]:
    """'telegram', 'whatsapp', or null for someone with neither chat."""
    return case(
        (users.c.telegram_user_id.is_not(None), "telegram"),
        (has_whatsapp(), "whatsapp"),
        else_=None,
    )


def owed_on_a_chat() -> ColumnElement[bool]:
    return and_(is_owed(), chat_channel().is_not(None))
