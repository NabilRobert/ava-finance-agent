"""What the front ends send Ava about a draft before it's saved.

Ava's answers to the draft routes are read as plain JSON objects for now
(ava_client: JsonObject); their response models are in src/ava/api/draft_models.py.
"""

from typing import TypedDict


class DraftChanges(TypedDict, total=False):
    """What to change on a draft before ✅; anything left out stays as Yosan read it."""

    amount_minor: int
    category: str
    transaction_name: str
