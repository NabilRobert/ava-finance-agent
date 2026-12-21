"""The entry a card shows, read once from Ava's JSON answer (bot/layout.py, the draft buttons,
WhatsApp's typed words).

Ava's draft routes come back as plain JSON objects (ava_client: JsonObject), in three shapes
that share the card's fields: a draft, a saved entry, and the entry a gone draft was saved
as. `card_entry_of` reads any of them the way the cards always did: a field that's missing,
null or empty counts as not set. Ava's response models send amounts as whole numbers, so
anything else raises TypeError rather than reaching a card.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import cast


@dataclass(frozen=True)
class CardEntry:
    """An entry as a card shows it: a draft, a saved entry or a gone draft's entry."""

    transaction_name: str
    amount_minor: int | None  # None while the person picks one of amount_choices
    amount_choices: tuple[int, ...]  # the amounts to pick from; empty once one is sure
    currency: str  # every draft and entry Ava sends carries one; never guessed here
    direction: str | None  # "spending" or "income"; None on a gone draft's entry
    category: str | None  # None until one is chosen, and on a gone draft's entry
    occurred_on: str | None  # "2026-12-16"; None on a gone draft's entry
    occurred_time: str | None  # "19:30"; None on older entries, which have a day only
    saved_at: str | None  # in the person's own time; None until it's saved
    confirm_currency: bool  # "25rb" was read as rupiah for a yen-home person (D39)


def card_entry_of(answer: Mapping[str, object]) -> CardEntry:
    """The card's fields of a draft, a saved entry or a gone draft's entry."""
    return CardEntry(
        transaction_name=str(answer["transaction_name"]),
        amount_minor=_amount_or_none(answer["amount_minor"]),
        amount_choices=_amount_choices(answer.get("amount_choices")),
        currency=str(answer["currency"]),
        direction=_text_if_set(answer.get("direction")),
        category=_text_if_set(answer.get("category")),
        occurred_on=_text_if_set(answer.get("occurred_on")),
        occurred_time=_text_if_set(answer.get("occurred_time")),
        saved_at=_text_if_set(answer.get("saved_at")),
        confirm_currency=bool(answer.get("confirm_currency")),
    )


def _text_if_set(value: object) -> str | None:
    """The value as text; None when it's missing, null or empty."""
    return str(value) if value else None


def _amount_or_none(value: object) -> int | None:
    """A whole amount, or None while there is none; TypeError for anything else."""
    if value is None or isinstance(value, int):
        return value
    raise TypeError(type(value).__name__)


def _amount_choices(value: object) -> tuple[int, ...]:
    """The amounts offered; none when the answer has none (missing or null)."""
    if value is None:
        return ()
    if not isinstance(value, list):
        raise TypeError(type(value).__name__)
    # isinstance can only say list, not what it holds; each choice is checked below.
    choices = cast("list[object]", value)
    return tuple(_whole_amount(choice) for choice in choices)


def _whole_amount(value: object) -> int:
    if not isinstance(value, int):
        raise TypeError(type(value).__name__)
    return value
