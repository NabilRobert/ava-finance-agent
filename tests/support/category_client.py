"""Drafting and confirming entries through Yosan's API, with a fake model for the category
guess (D31): what the category tests share (test_categories.py, test_custom_category_filing.py).
"""

import dataclasses
import uuid
from collections.abc import Sequence

import httpx

from ava.ask.answer import AskServices
from ava.entries.categoriser import Guess
from ava.metadata.vocabulary import ErrorType
from ava.recording import ModelUsage, StepFailedError
from tests.support.ava_client import headers
from tests.support.entry_json import EntryDraftJson, SavedEntryJson
from tests.support.scripted_model import failing_model, services_with

USAGE = ModelUsage("gpt-5.4-mini", 120, 3)


class FakeCategoriser:
    """Answers with a fixed category, or fails; remembers every name it was asked about."""

    def __init__(self, category: str = "Hiburan", fails: bool = False) -> None:
        self.category, self.fails = category, fails
        self.asked: list[str] = []
        self.offered: list[str] = []

    async def guess(self, name: str, choices: Sequence[str]) -> Guess:
        self.asked.append(name)
        self.offered = list(choices)
        if self.fails:
            raise StepFailedError(ErrorType.TIMEOUT)
        return Guess(self.category, USAGE)


def services_for(categoriser: FakeCategoriser, monthly_budget_usd: float = 3.0) -> AskServices:
    return dataclasses.replace(
        services_with(failing_model(), monthly_budget_usd), categoriser=categoriser
    )


async def draft_entry(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> EntryDraftJson:
    body = {"user_id": str(user_id), "text": text}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


async def confirm_draft(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str, **changes: object
) -> SavedEntryJson:
    body = {"user_id": str(user_id), **changes}
    url = f"/v1/entries/drafts/{draft_id}/confirm"
    return (await client.post(url, json=body, headers=headers())).json()
