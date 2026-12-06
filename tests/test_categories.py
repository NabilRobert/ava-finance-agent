"""Which category an entry goes in (D31): taught words, then the word lists, then a model's
guess for what the lists can't place, then Lainnya; and the person's change is remembered.

The model is a fake that records what it was asked, so no test reaches a real one.
"""

import asyncio
import dataclasses
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import func, select

from ava import categoriser as categoriser_module
from ava.ask import AskServices
from ava.categories import words_of
from ava.categoriser import Guess, ModelCategoriser
from ava.content.tables import category_words, model_spend
from ava.deletion import GRACE_PERIOD, purge_due_deletions, request_deletion
from ava.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import steps
from ava.metadata.vocabulary import ErrorType, OwnerKind, StepKind
from ava.recording import ModelUsage, StepFailedError
from tests.ava_client import add_person, ava_client, headers
from tests.conftest import Databases
from tests.scripted_model import failing_model, services_with

USAGE = ModelUsage("gpt-5-mini", 120, 3)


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


def _services(categoriser: FakeCategoriser, spend_cap_usd: float = 3.0) -> AskServices:
    return dataclasses.replace(
        services_with(failing_model(), spend_cap_usd), categoriser=categoriser
    )


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> dict[str, Any]:
    body = {"user_id": str(user_id), "text": text}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


async def _confirm(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str, **changes: object
) -> dict[str, Any]:
    body = {"user_id": str(user_id), **changes}
    url = f"/v1/entries/drafts/{draft_id}/confirm"
    return (await client.post(url, json=body, headers=headers())).json()


async def _count(databases: Databases, table: Any) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(table)) or 0


def test_only_words_that_could_name_a_thing_are_kept() -> None:
    assert words_of("Beli 2 tiket Avengers: Doomsday di XXI") == [
        "tiket",
        "avengers",
        "doomsday",
        "xxi",
    ]


async def test_a_listed_word_decides_without_asking_the_model(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser()
    async with ava_client(databases.app, _services(model)) as client:
        draft = await _draft(client, user_id, "kopi 35rb")
    assert draft["category"] == "Makan"
    assert model.asked == []


async def test_the_model_places_a_name_the_lists_cannot(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Hiburan")
    async with ava_client(databases.app, _services(model)) as client:
        draft = await _draft(client, user_id, "avengers doomsday 48rb")
    assert draft["category"] == "Hiburan"
    assert model.asked == ["avengers doomsday"]  # the entry's name only, nothing else
    assert "Gaji" not in model.offered and "Lainnya" in model.offered  # spending categories


async def test_the_guess_is_recorded_and_counts_toward_the_cap(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _services(FakeCategoriser())) as client:
        await _draft(client, user_id, "starbucks 60rb")
    async with databases.owner.connect() as connection:
        step = (
            await connection.execute(select(steps).where(steps.c.step_kind == StepKind.CATEGORISE))
        ).one()
    assert (step.input_tokens, step.status) == (120, "succeeded")
    assert await _count(databases, model_spend) == 1


async def test_a_failed_guess_leaves_lainnya_and_the_draft_still_works(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _services(FakeCategoriser(fails=True))) as client:
        draft = await _draft(client, user_id, "avengers doomsday 48rb")
    assert (draft["status"], draft["category"]) == ("draft", "Lainnya")
    async with databases.owner.connect() as connection:
        failed = await connection.scalar(
            select(steps.c.error_type).where(steps.c.step_kind == StepKind.CATEGORISE)
        )
    assert failed == "timeout"


async def test_no_guess_once_the_cap_is_reached(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser()
    async with ava_client(databases.app, _services(model, spend_cap_usd=0)) as client:
        draft = await _draft(client, user_id, "avengers doomsday 48rb")
    assert (draft["status"], draft["category"]) == ("draft", "Lainnya")  # not refused
    assert model.asked == []


async def test_a_changed_category_is_remembered_over_the_model(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Belanja")
    async with ava_client(databases.app, _services(model)) as client:
        first = await _draft(client, user_id, "avengers doomsday 48rb")
        saved = await _confirm(client, user_id, first["draft_id"], category="Hiburan")
        later = await _draft(client, user_id, "avengers endgame 50rb")
    assert (saved["status"], saved["category"]) == ("saved", "Hiburan")
    assert later["category"] == "Hiburan"
    assert model.asked == ["avengers doomsday"]  # asked once, before it was taught


async def test_a_taught_word_wins_over_the_word_lists(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _services(FakeCategoriser())) as client:
        first = await _draft(client, user_id, "kopi kantor 35rb")
        await _confirm(client, user_id, first["draft_id"], category="Tagihan")
        later = await _draft(client, user_id, "kopi kantor 40rb")
    assert later["category"] == "Tagihan"


async def test_what_one_person_teaches_stays_theirs(databases: Databases) -> None:
    teacher, other = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app, _services(FakeCategoriser("Belanja"))) as client:
        first = await _draft(client, teacher, "avengers doomsday 48rb")
        await _confirm(client, teacher, first["draft_id"], category="Hiburan")
        theirs = await _draft(client, other, "avengers doomsday 48rb")
    assert theirs["category"] == "Belanja"  # the model's guess, not the teacher's word


async def test_a_category_outside_the_list_is_refused_and_nothing_saved(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _services(FakeCategoriser())) as client:
        draft = await _draft(client, user_id, "kopi 35rb")
        answer = await _confirm(client, user_id, draft["draft_id"], category="Pizza")
    assert answer["status"] == "unknown_category"
    assert await _count(databases, category_words) == 0


async def test_the_draft_offers_the_categories_to_choose_from(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _services(FakeCategoriser())) as client:
        spending = await _draft(client, user_id, "kopi 35rb")
        income = await _draft(client, user_id, "gajian 5jt")
    assert "Hiburan" in spending["category_choices"] and "Lainnya" in spending["category_choices"]
    assert income["category_choices"] == ["Gaji", "Pemasukan Lain"]


async def test_a_form_entry_gets_a_category_too(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    body = {
        "user_id": str(user_id),
        "transaction_name": "Netflix",
        "amount_minor": 186000,
        "occurred_on": "2026-12-05",
    }
    async with ava_client(databases.app, _services(FakeCategoriser())) as client:
        draft = (await client.post("/v1/entries/drafts/form", json=body, headers=headers())).json()
    assert draft["category"] == "Hiburan"


def _replying(*replies: str) -> FunctionModel:
    answers = iter(replies)

    def reply(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[TextPart(next(answers))])

    return FunctionModel(reply)


async def test_the_model_s_reply_must_be_a_category_from_the_list() -> None:
    guess = await ModelCategoriser(_replying("hiburan."), "gpt-5-mini").guess(
        "x", ["Makan", "Hiburan"]
    )
    assert guess.category == "Hiburan"


async def test_a_model_that_never_names_a_category_fails_the_step() -> None:
    model = ModelCategoriser(_replying("movies", "entertainment"), "gpt-5-mini")
    with pytest.raises(StepFailedError) as failure:
        await model.guess("x", ["Makan", "Hiburan"])
    assert failure.value.error_type == ErrorType.MODEL_ERROR


async def test_a_slow_model_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    async def slow(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        await asyncio.sleep(1)
        return ModelResponse(parts=[TextPart("Makan")])

    monkeypatch.setattr(categoriser_module, "CATEGORISE_TIMEOUT_SECONDS", 0.01)
    with pytest.raises(StepFailedError) as failure:
        await ModelCategoriser(FunctionModel(slow), "gpt-5-mini").guess("x", ["Makan"])
    assert failure.value.error_type == ErrorType.TIMEOUT


async def test_deleting_a_person_forgets_the_words_they_taught(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _services(FakeCategoriser("Belanja"))) as client:
        draft = await _draft(client, user_id, "avengers doomsday 48rb")
        await _confirm(client, user_id, draft["draft_id"], category="Hiburan")
    assert await _count(databases, category_words) == 2  # "avengers", "doomsday"
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        await request_deletion(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), now)
    await purge_due_deletions(databases.owner, now + GRACE_PERIOD * 2, FileStore(tmp_path))
    assert await _count(databases, category_words) == 0
