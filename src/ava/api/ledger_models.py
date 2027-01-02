"""The ledger's answers as JSON shapes: categories, saved entries, fixes, totals and receipts.
Each route sets one as its `response_model`, so the API documents it and a field is named once.
The admin's activity page has its own shapes in activity_models.py.

The work that builds an answer (src/ava/entries/) returns these models too, so the shape
isn't written twice. This module imports nothing from FastAPI or the routes, which keeps that
import one-way. The bot and the web read the same shapes as TypedDicts in src/ava_client/.
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, PlainSerializer

from ava.entries.totals import Grain
from ava.metadata.vocabulary import EntryDirection

# A moment written as Python's isoformat ("…+00:00"), as the routes with no response model
# wrote it before these models. Pydantic's own form ends in "Z"; the activity route always
# went through Pydantic, so its models (activity_models.py) keep plain `datetime` and "Z".
type IsoMoment = Annotated[datetime, PlainSerializer(datetime.isoformat, return_type=str)]


class CustomCategoryResponse(BaseModel):
    """One of the owner's own categories (D60), as the pickers draw it."""

    category_id: uuid.UUID
    name: str
    direction: EntryDirection
    colour: str  # one of own_lists.COLOURS
    icon: str  # one of entries/custom_categories.ICONS


class CategoriesResponse(BaseModel):
    """Every category an entry may go in, and the looks a new one may take."""

    built_in: dict[EntryDirection, list[str]]  # the fixed list (D31), per direction
    custom: list[CustomCategoryResponse]
    colours: list[str]
    icons: list[str]
    max_custom: int  # how many of their own an owner may have


class CategoryAddedResponse(BaseModel):
    """A new category, its name capitalised and its look picked if none was given."""

    status: Literal["added"] = "added"
    category: CustomCategoryResponse


class CategoryChangedResponse(BaseModel):
    """The category after a rename, recolour or new icon."""

    status: Literal["changed"] = "changed"
    category: CustomCategoryResponse


class CategoryDeletedResponse(BaseModel):
    """The category is gone; `moved` entries now sit under the category the caller named."""

    status: Literal["deleted"] = "deleted"
    moved: int


class DeletedResponse(BaseModel):
    """The entry or receipt is gone."""

    status: Literal["deleted"] = "deleted"


class AttachedResponse(BaseModel):
    """A receipt kept on its entry (entries/attach.py). A refusal or failure comes back as
    the recorder writes it (ava/request/recorded.py), with the HTTP status its reason maps to."""

    request_id: uuid.UUID
    attachment_id: uuid.UUID
    status: Literal["attached"] = "attached"


class EntryResponse(BaseModel):
    """A saved entry as the list shows it: the columns of entries/search.py's ENTRY_COLUMNS."""

    entry_id: uuid.UUID
    transaction_name: str
    amount_minor: int  # whole rupiah or yen; cents only for currencies that have them (D39)
    currency: str  # IDR or JPY today (parsing/amount.py: Currency)
    occurred_on: date
    occurred_time: str | None  # "19:30"; None on entries from before migration 0028
    direction: EntryDirection
    category: str | None  # None until one is picked ("Pilih kategori")
    saved_at: IsoMoment | None  # None on entries from before migration 0024
    edited_at: IsoMoment | None  # None until the entry is first changed


class EntryChangedResponse(BaseModel):
    """The entry after the person's change."""

    status: Literal["changed"] = "changed"
    entry: EntryResponse


class LoanEffectResponse(BaseModel):
    """The loan an entry pays, as it is and as a change to the entry would leave it (D162)."""

    holding_id: uuid.UUID
    name: str
    currency: str  # the loan's, which is also the entry's
    before_minor: int
    after_minor: int  # the same as before when the change does nothing to the loan
    is_closed: bool  # a closed loan stays closed: only its history changes


class LoanPreviewResponse(BaseModel):
    """What changing or deleting an entry would do to its loan. Nothing was saved."""

    status: Literal["previewed"] = "previewed"
    loan: LoanEffectResponse | None  # None: the entry pays no loan, or assets are off


class FieldChangeResponse(BaseModel):
    """One field the admin fixed: its value before and after. An amount stays a number;
    a day or a time is text."""

    before: str | int | None  # None: the field was empty before the fix (no category, no time)
    after: str | int | None  # None: the fix emptied the field


class EntryFixedResponse(BaseModel):
    """The admin's fix to someone's entry, and whom to tell about it on Telegram."""

    status: Literal["fixed"] = "fixed"
    entry: EntryResponse  # the entry after the fix
    changes: dict[str, FieldChangeResponse]  # by field name; empty when nothing changed
    owner_user_id: uuid.UUID
    telegram_user_id: int | None  # None for someone without Telegram (WhatsApp only)
    language: str | None  # None until they pick one: the bot's default


class PeriodTotalResponse(BaseModel):
    """Money in one day, month or year of the range, for one direction and currency."""

    period: str  # "2026-12-08", "2026-12" or "2026" (entries/totals.py: PERIOD_FORMAT)
    direction: EntryDirection
    currency: str
    total_minor: int  # whole rupiah or yen; cents only for currencies that have them (D39)


class CategoryTotalResponse(BaseModel):
    """Money in one category over the range, for one direction and currency."""

    category: str  # Lainnya holds the entries with no category yet, as the pages show them
    direction: EntryDirection
    currency: str
    total_minor: int  # whole rupiah or yen (D39)


class TotalsResponse(BaseModel):
    """Wawasan's bars and category list for a range of days."""

    grain: Grain
    periods: list[PeriodTotalResponse]
    categories: list[CategoryTotalResponse]
    first_day: date | None  # the oldest entry's day, where "all time" starts; None: no entries


class EntryCountResponse(BaseModel):
    """How many entries in a range have no category, for one direction and currency."""

    direction: EntryDirection
    currency: str
    uncategorised: int


class WeekdayTotalResponse(BaseModel):
    """Money on one weekday over the range, for one direction and currency."""

    weekday: int  # 1 is Monday, 7 is Sunday, as ISO counts
    direction: EntryDirection
    currency: str
    total_minor: int  # whole rupiah or yen (D39)


class HighlightsResponse(BaseModel):
    """Wawasan's highlights for a range: counts, the biggest entries and money per weekday."""

    counts: list[EntryCountResponse]
    biggest: list[EntryResponse]  # the largest few per direction and currency, largest first
    weekdays: list[WeekdayTotalResponse]
