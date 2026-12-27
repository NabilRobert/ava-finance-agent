"""Which category an entry goes in (D31, D123): taught words, the owner's own categories,
then the word lists, then a model's guess for what the lists can't place, then Lainnya; and
the person's change is remembered.

The model is a fake that records what it was asked, so no test reaches a real one.
"""

import asyncio
import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import Table, func, select

from ava.content.tables import category_words, model_spend
from ava.deletion.owners import GRACE_PERIOD, purge_due_deletions, request_deletion
from ava.entries import categoriser as categoriser_module
from ava.entries.categoriser import ModelCategoriser
from ava.entries.file_store import FileStore
from ava.entries.taught_words import words_of
from ava.metadata.records import Owner
from ava.metadata.tables import steps
from ava.metadata.vocabulary import ErrorType, OwnerKind, StepKind
from ava.request.recording import StepFailedError

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.category_client import FakeCategoriser, confirm_draft, draft_entry, services_for


async def _count(databases: Databases, table: Table) -> int:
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
    async with ava_client(databases.app, services_for(model)) as client:
        draft = await draft_entry(client, user_id, "kopi 35rb")
    assert draft["category"] == "Makan"
    assert model.asked == []


async def test_the_model_places_a_name_the_lists_cannot(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Hiburan")
    async with ava_client(databases.app, services_for(model)) as client:
        draft = await draft_entry(client, user_id, "avengers doomsday 48rb")
    assert draft["category"] == "Hiburan"
    assert model.asked == ["avengers doomsday"]  # the entry's name only, nothing else
    assert "Gaji" not in model.offered and "Lainnya" in model.offered  # spending categories


async def test_the_guess_is_recorded_and_counts_toward_the_cap(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        await draft_entry(client, user_id, "avengers doomsday 60rb")  # on no list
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
    async with ava_client(databases.app, services_for(FakeCategoriser(fails=True))) as client:
        draft = await draft_entry(client, user_id, "avengers doomsday 48rb")
    assert (draft["status"], draft["category"]) == ("draft", "Lainnya")
    async with databases.owner.connect() as connection:
        failed = await connection.scalar(
            select(steps.c.error_type).where(steps.c.step_kind == StepKind.CATEGORISE)
        )
    assert failed == "timeout"


async def test_no_guess_once_the_cap_is_reached(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser()
    async with ava_client(databases.app, services_for(model, monthly_budget_usd=0)) as client:
        draft = await draft_entry(client, user_id, "avengers doomsday 48rb")
    assert (draft["status"], draft["category"]) == ("draft", "Lainnya")  # not refused
    assert model.asked == []


async def test_a_changed_category_is_remembered_over_the_model(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Belanja")
    async with ava_client(databases.app, services_for(model)) as client:
        first = await draft_entry(client, user_id, "avengers doomsday 48rb")
        saved = await confirm_draft(client, user_id, first["draft_id"], category="Hiburan")
        later = await draft_entry(client, user_id, "avengers endgame 50rb")
    assert (saved["status"], saved["category"]) == ("saved", "Hiburan")
    assert later["category"] == "Hiburan"
    assert model.asked == ["avengers doomsday"]  # asked once, before it was taught


async def test_a_taught_word_wins_over_the_word_lists(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        first = await draft_entry(client, user_id, "kopi kantor 35rb")
        await confirm_draft(client, user_id, first["draft_id"], category="Tagihan")
        later = await draft_entry(client, user_id, "kopi kantor 40rb")
    assert later["category"] == "Tagihan"


async def _add_own_category(client: httpx.AsyncClient, user_id: uuid.UUID, name: str) -> None:
    body = {
        "user_id": str(user_id),
        "name": name,
        "direction": "spending",
        "colour": "gold",
        "icon": "coffee",
    }
    await client.post("/v1/categories", json=body, headers=headers())


async def test_an_own_category_named_in_the_entry_comes_before_the_lists(
    databases: Databases,
) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser()
    async with ava_client(databases.app, services_for(model)) as client:
        await _add_own_category(client, user_id, "Kucing")
        draft = await draft_entry(client, user_id, "makanan kucing 50rb")
    assert draft["category"] == "Kucing"  # not Belanja, the lists' answer
    assert model.asked == []


async def test_a_taught_word_comes_before_an_own_category(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        await _add_own_category(client, user_id, "Kucing")
        first = await draft_entry(client, user_id, "makanan kucing 50rb")
        await confirm_draft(client, user_id, first["draft_id"], category="Belanja")
        later = await draft_entry(client, user_id, "makanan kucing 55rb")
    assert later["category"] == "Belanja"


async def test_what_one_person_teaches_stays_theirs(databases: Databases) -> None:
    teacher, other = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser("Belanja"))) as client:
        first = await draft_entry(client, teacher, "avengers doomsday 48rb")
        await confirm_draft(client, teacher, first["draft_id"], category="Hiburan")
        theirs = await draft_entry(client, other, "avengers doomsday 48rb")
    assert theirs["category"] == "Belanja"  # the model's guess, not the teacher's word


async def test_a_category_outside_the_list_is_refused_and_nothing_saved(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        draft = await draft_entry(client, user_id, "kopi 35rb")
        answer = await confirm_draft(client, user_id, draft["draft_id"], category="Pizza")
    assert answer["status"] == "unknown_category"
    assert await _count(databases, category_words) == 0


async def test_the_draft_offers_the_categories_to_choose_from(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        spending = await draft_entry(client, user_id, "kopi 35rb")
        income = await draft_entry(client, user_id, "gajian 5jt")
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
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        draft = (await client.post("/v1/entries/drafts/form", json=body, headers=headers())).json()
    assert draft["category"] == "Hiburan"


def _replying(*replies: str) -> FunctionModel:
    answers = iter(replies)

    def reply(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[TextPart(next(answers))])

    return FunctionModel(reply)


async def test_the_model_s_reply_must_be_a_category_from_the_list() -> None:
    guess = await ModelCategoriser(_replying("hiburan."), "gpt-5.4-mini").guess(
        "x", ["Makan", "Hiburan"]
    )
    assert guess.category == "Hiburan"


async def test_a_model_that_never_names_a_category_fails_the_step() -> None:
    model = ModelCategoriser(_replying("movies", "entertainment"), "gpt-5.4-mini")
    with pytest.raises(StepFailedError) as failure:
        await model.guess("x", ["Makan", "Hiburan"])
    assert failure.value.error_type == ErrorType.MODEL_ERROR


async def test_a_slow_model_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    async def slow(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        await asyncio.sleep(1)
        return ModelResponse(parts=[TextPart("Makan")])

    monkeypatch.setattr(categoriser_module, "CATEGORISE_TIMEOUT_SECONDS", 0.01)
    with pytest.raises(StepFailedError) as failure:
        await ModelCategoriser(FunctionModel(slow), "gpt-5.4-mini").guess("x", ["Makan"])
    assert failure.value.error_type == ErrorType.TIMEOUT


async def test_deleting_a_person_forgets_the_words_they_taught(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser("Belanja"))) as client:
        draft = await draft_entry(client, user_id, "avengers doomsday 48rb")
        await confirm_draft(client, user_id, draft["draft_id"], category="Hiburan")
    assert await _count(databases, category_words) == 3  # the whole name and its two words
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        await request_deletion(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), now)
    await purge_due_deletions(databases.owner, now + GRACE_PERIOD * 2, FileStore(tmp_path))
    assert await _count(databases, category_words) == 0
