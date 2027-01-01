"""The fields a person sends with an entry or a question, defined once.

The web back end takes these from the browser as they are (`src/web/routes/entries.py`),
then adds the signed-in person's id from the session. Yosan's API takes the same fields
plus `user_id` (and, for a message or a question, the channel), by subclassing them in
its route modules. So a limit or a type changes in one place, and the web refuses a bad
value as Yosan would rather than passing it on.
"""

import uuid
from datetime import date, time
from typing import Self

from pydantic import BaseModel, Field, model_validator

from ava.metadata.vocabulary import EntryDirection
from ava.parsing.amount import MAX_ENTRY_RUPIAH, MAX_ENTRY_YEN, Currency
from ava.request.fields import BoundedDay, CategoryName, EntryName, FreeText

MAX_MESSAGE_CHARS = 4096  # Telegram's limit on one text message
MAX_QUESTION_CHARS = 2000


class EntryFilterFields(BaseModel):
    business_id: uuid.UUID | None = None
    date_from: date | None = None
    date_to: date | None = None
    direction: EntryDirection | None = None


class MessageFields(BaseModel):
    business_id: uuid.UUID | None = None
    text: FreeText = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    # Spending or income as the person picked it on the web; None reads it from the words.
    direction: EntryDirection | None = None


class EntryFormFields(BaseModel):
    business_id: uuid.UUID | None = None
    transaction_name: EntryName
    amount_minor: int = Field(gt=0, le=MAX_ENTRY_RUPIAH)
    direction: EntryDirection = EntryDirection.SPENDING
    occurred_on: BoundedDay
    occurred_time: time | None = None  # None: now, on the person's clock
    currency: Currency | None = None  # None: the person's home currency (D39)

    @model_validator(mode="after")
    def yen_fits_its_ledger_and_limit(self) -> Self:
        if self.currency is not Currency.JPY:
            return self
        if self.business_id is not None:
            raise ValueError("yen is kept in a person's own notes only, not a business's (D39)")
        if self.amount_minor > MAX_ENTRY_YEN:
            raise ValueError(f"a yen entry is at most ¥{MAX_ENTRY_YEN:,}")
        return self


class ConfirmFields(BaseModel):
    """Corrections made while confirming a draft; each one left out keeps the draft's."""

    business_id: uuid.UUID | None = None
    amount_minor: int | None = None
    category: CategoryName | None = None
    transaction_name: EntryName | None = None
    occurred_on: BoundedDay | None = None
    occurred_time: time | None = None


class DraftChangeFields(BaseModel):
    """A draft changed before ✅ (draft_changes.py); each one left out stays as it reads."""

    business_id: uuid.UUID | None = None
    transaction_name: EntryName | None = None
    amount_minor: int | None = Field(default=None, gt=0, le=MAX_ENTRY_RUPIAH)
    category: CategoryName | None = None
    occurred_on: BoundedDay | None = None
    occurred_time: time | None = None
    direction: EntryDirection | None = None  # flipped on the card; the category follows
    loan_id: uuid.UUID | None = None  # D162: the loan it pays, one of the draft's loan_choices
    # D162: how much the loan on the draft goes down, when it isn't the whole payment.
    loan_amount_minor: int | None = Field(default=None, gt=0, le=MAX_ENTRY_RUPIAH)
    leaves_loan_alone: bool | None = None  # True: save only the spending; False: undo that


class EntryChangeFields(BaseModel):
    business_id: uuid.UUID | None = None
    transaction_name: EntryName | None = None
    amount_minor: int | None = Field(default=None, gt=0, le=MAX_ENTRY_RUPIAH)
    occurred_on: BoundedDay | None = None
    occurred_time: time | None = None
    direction: EntryDirection | None = None
    category: CategoryName | None = None
    remember_category: bool = False  # "Ingat untuk …" (D31)


class QuestionFields(BaseModel):
    business_id: uuid.UUID | None = None
    question: FreeText = Field(min_length=1, max_length=MAX_QUESTION_CHARS)


# People's own categories (D60): what the web and Yosan's API both read.


class NewCategoryFields(BaseModel):
    business_id: uuid.UUID | None = None
    name: CategoryName
    direction: EntryDirection
    colour: str | None = Field(default=None, max_length=20)  # None: Yosan picks the next
    icon: str | None = Field(default=None, max_length=30)  # None: the tag


class CategoryChangeFields(BaseModel):
    business_id: uuid.UUID | None = None
    name: CategoryName | None = None
    colour: str | None = Field(default=None, max_length=20)
    icon: str | None = Field(default=None, max_length=30)
