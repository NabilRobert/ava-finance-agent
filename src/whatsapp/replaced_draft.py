"""The line a new draft's message carries when it takes the place of one left unsaved (D116).

WhatsApp's "ya" can only mean the newest draft (chat_state.py), so a second entry leaves the
first unsaved in Ava, where it runs out by itself. The new card, or the name question of a
bare amount, then names the older draft in one more line in the same message, so it costs no
reply.

The line must never say something false:
- only a different draft is a replacement: a picked amount, an "ubah" edit, a named bare
  amount and WAHA's retry of the same message all show the same draft again;
- a saved or dropped draft is gone from the chat state ("ya" and "batal" take it first), so
  it's never named;
- "wasn't saved" is true of anything still open here, including a draft that ran out in Ava
  or was open when the account froze. A deleted account's next one has a new id.

Resending only the text of a draft with a receipt photo would lose the photo, so that line
asks for the photo again, with its caption.
"""

from collections.abc import Mapping
from typing import Final

from bot import replies
from whatsapp.chat_state import OpenDraft
from whatsapp.context import Voice
from whatsapp.name_wait import without_formatting_marks

MAX_NAME_CHARS: Final = 40  # a long name would bury the new card under the notice
NAME_AND_AMOUNT: Final = " · "  # as the card's own lines join their parts


def noted(
    texts: list[str], older: OpenDraft | None, draft: Mapping[str, object], voice: Voice
) -> list[str]:
    """`texts`, the first starting with the replaced-draft line when `draft` replaces `older`."""
    line = replaced_line(older, str(draft.get("draft_id")), voice)
    if line is None or not texts:
        return texts
    return [f"{line}\n\n{texts[0]}", *texts[1:]]


def replaced_line(older: OpenDraft | None, new_draft_id: str, voice: Voice) -> str | None:
    """The line naming `older`, or None when nothing was open or it's the same draft."""
    if older is None or older.draft_id == new_draft_id:
        return None
    if older.photo is not None:
        return voice.own.draft_replaced_with_photo.format(draft=_described(older))
    return voice.own.draft_replaced.format(draft=_described(older))


def _described(older: OpenDraft) -> str:
    """ "kopi · Rp35.000"; the name alone while its amount was still being chosen."""
    name = _shortened(without_formatting_marks(older.name))
    if older.amount_minor is None or older.amount_choices:
        return name
    return f"{name}{NAME_AND_AMOUNT}{replies.money(older.amount_minor, older.currency)}"


def _shortened(name: str) -> str:
    """The name, its spaces evened out, cut to MAX_NAME_CHARS."""
    even = " ".join(name.split())
    if len(even) <= MAX_NAME_CHARS:
        return even
    return even[: MAX_NAME_CHARS - len(replies.SHORTENED)].rstrip() + replies.SHORTENED
