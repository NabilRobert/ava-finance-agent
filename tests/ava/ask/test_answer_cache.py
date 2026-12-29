"""The answer cache: repeats answered without the model, and never a stale answer (phase 3)."""

import json
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from pydantic_ai.messages import ToolReturnPart
from sqlalchemy import func, select, update

from ava.ask.answer import AskServices
from ava.ask.answer_cache import clean_question, data_version
from ava.ask.record import DoneEvent
from ava.content.cache_tables import answer_cache
from ava.content.tables import attachments, ledger_entries, memberships, users
from ava.database.owner_scope import scope_to
from ava.deletion.owners import purge_due_deletions, request_deletion
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import requests, steps
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person, attach_form, ava_client, headers, jpeg
from ...support.scripted_model import found_entries, scripted_model, services_with

MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}
# "Before" is a changer, so code never answers it (D155): the model's answer is cached.
QUESTION = "What did I pay for internet before April?"


class CountingAnswers:
    """Cites every entry the tool returned, and counts how often the model was asked."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, results: list[ToolReturnPart]) -> str:
        self.calls += 1
        ids = [entry["entry_id"] for entry in found_entries(results)]
        return "You paid " + " ".join(f"[entry:{entry_id}]" for entry_id in ids)


async def _add_entry(databases: Databases, user_id: uuid.UUID) -> uuid.UUID:
    entry_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=entry_id,
                user_id=user_id,
                transaction_name="Internet bill",
                amount_minor=350000,
                currency="IDR",
                occurred_on=date(2026, 3, 12),
            )
        )
    return entry_id


async def _ask(
    databases: Databases, user_id: uuid.UUID, services: AskServices, question: str = QUESTION
) -> DoneEvent:
    """The final event of one question."""
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(user_id), "question": question}
        response = await client.post("/v1/questions", json=body, headers=headers())
    return json.loads(response.text.splitlines()[-1])


def _counting_services() -> tuple[AskServices, CountingAnswers]:
    answers = CountingAnswers()
    return services_with(scripted_model(MARCH, answers)), answers


async def test_the_same_question_again_is_answered_from_the_cache(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _add_entry(databases, user_id)
    services, answers = _counting_services()
    first = await _ask(databases, user_id, services)
    again = await _ask(databases, user_id, services, "what did i pay for internet  before april")
    assert answers.calls == 1
    assert (first["is_cached"], again["is_cached"]) == (False, True)
    assert again["citations"] == first["citations"]
    assert again["request_id"] != first["request_id"]


async def test_a_cache_hit_is_recorded_with_no_model_step(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    services, _ = _counting_services()
    await _ask(databases, user_id, services)
    again = await _ask(databases, user_id, services)
    async with databases.owner.connect() as connection:
        hit = await connection.scalar(
            select(requests.c.cache_hit).where(requests.c.request_id == again["request_id"])
        )
        kinds = (
            await connection.scalars(
                select(steps.c.step_kind).where(steps.c.request_id == again["request_id"])
            )
        ).all()
    assert hit is True
    assert sorted(kinds) == ["cache_lookup", "gate"]


async def test_no_stale_answer_after_an_entry_is_added(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    first_entry = await _add_entry(databases, user_id)
    services, answers = _counting_services()
    await _ask(databases, user_id, services)
    second_entry = await _add_entry(databases, user_id)
    again = await _ask(databases, user_id, services)
    assert answers.calls == 2
    assert again["is_cached"] is False
    assert set(again["citations"]) == {str(first_entry), str(second_entry)}


async def test_changing_or_deleting_an_entry_raises_the_owners_version(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    entry_id = await _add_entry(databases, user_id)
    seen: list[int] = []
    async with databases.app.begin() as connection:
        await scope_to(connection, owner)
        seen.append(await data_version(connection, owner))
        renamed = update(ledger_entries).values(transaction_name="Wifi")
        await connection.execute(renamed.where(ledger_entries.c.entry_id == entry_id))
        seen.append(await data_version(connection, owner))
        await connection.execute(
            ledger_entries.delete().where(ledger_entries.c.entry_id == entry_id)
        )
        seen.append(await data_version(connection, owner))
    assert seen == [1, 2, 3]


async def test_removing_a_photo_raises_the_owners_version(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with ava_client(databases.app) as client:
        photo = {"file": ("r.jpg", jpeg(), "image/jpeg")}
        await client.post(
            "/v1/attachments", data=attach_form(user_id), files=photo, headers=headers()
        )
    async with databases.app.begin() as connection:
        await scope_to(connection, owner)
        before = await data_version(connection, owner)
        await connection.execute(attachments.delete())
        assert await data_version(connection, owner) == before + 1


async def test_another_owner_never_gets_my_cached_answer(databases: Databases) -> None:
    me, someone_else = await add_person(databases.app), await add_person(databases.app)
    await _add_entry(databases, me)
    services, answers = _counting_services()
    await _ask(databases, me, services)
    theirs = await _ask(databases, someone_else, services)
    assert answers.calls == 2
    assert (theirs["is_cached"], theirs["citations"]) == (False, [])


async def test_a_member_removed_from_the_business_gets_no_cached_answer(
    databases: Databases,
) -> None:
    business_id = uuid.uuid4()
    member = await add_person(databases.app, business_id=business_id)
    services, _ = _counting_services()
    body = {"user_id": str(member), "business_id": str(business_id), "question": QUESTION}
    async with ava_client(databases.app, services) as client:
        first = await client.post("/v1/questions", json=body, headers=headers())
        async with databases.app.begin() as connection:
            await connection.execute(memberships.delete())
        again = await client.post("/v1/questions", json=body, headers=headers())
    assert first.status_code == 200
    assert (again.status_code, again.json()["reason"]) == (403, "not_a_member")


async def test_a_business_entry_raises_the_business_version_not_the_members(
    databases: Databases,
) -> None:
    business_id = uuid.uuid4()
    member = await add_person(databases.app, business_id=business_id)
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                business_id=business_id,
                transaction_name="Supplier invoice",
                amount_minor=900000,
                currency="IDR",
                occurred_on=date(2026, 3, 2),
            )
        )
        business = Owner(kind=OwnerKind.BUSINESS, owner_id=business_id)
        person = Owner(kind=OwnerKind.USER, owner_id=member)
        versions = (
            await data_version(connection, business),
            await data_version(connection, person),
        )
    assert versions == (1, 0)


async def test_an_ungrounded_answer_is_not_kept(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    invented = scripted_model(None, lambda _results: f"You paid 1 IDR [entry:{uuid.uuid4()}]")
    await _ask(databases, user_id, services_with(invented))
    async with databases.owner.connect() as connection:
        assert await connection.scalar(select(func.count()).select_from(answer_cache)) == 0


async def test_an_expired_answer_is_asked_again(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    services, answers = _counting_services()
    await _ask(databases, user_id, services)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(answer_cache).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    again = await _ask(databases, user_id, services)
    assert (answers.calls, again["is_cached"]) == (2, False)


@pytest.mark.usefixtures("japanese_on")
async def test_a_short_question_is_asked_again_after_the_person_changes_language(
    databases: Databases,
) -> None:
    """ "saham?" is too short to tell, so it is answered in the saved language; an answer
    kept in the old one must not come back after the person switches."""
    user_id = await add_person(databases.app)
    services, answers = _counting_services()
    await _ask(databases, user_id, services, "saham?")
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(language="ja")
        )
    again = await _ask(databases, user_id, services, "saham?")
    assert (answers.calls, again["is_cached"]) == (2, False)


async def test_a_question_is_asked_again_after_the_home_currency_changes(
    databases: Databases,
) -> None:
    """Answers name sums in the home currency: one kept in rupiah must not come back
    after the person switches their home to yen. "Sebelum" keeps it the model's (D155)."""
    user_id = await add_person(databases.app)
    services, answers = _counting_services()
    await _ask(databases, user_id, services, "berapa total pengeluaran saya sebelum april?")
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(home_currency="JPY")
        )
    again = await _ask(databases, user_id, services, "berapa total pengeluaran saya sebelum april?")
    assert (answers.calls, again["is_cached"]) == (2, False)


async def test_deletion_removes_the_owners_cached_answers(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await add_person(databases.app)
    await _add_entry(databases, user_id)
    await _ask(databases, user_id, _counting_services()[0])
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        await request_deletion(connection, owner, now)
    async with databases.owner.connect() as connection:
        assert await connection.scalar(select(func.count()).select_from(answer_cache)) == 0
    await purge_due_deletions(databases.owner, now + timedelta(days=4), FileStore(tmp_path))
    async with databases.owner.connect() as connection:
        assert await data_version(connection, owner) == 0


def test_a_question_is_cleaned_before_it_is_keyed() -> None:
    assert clean_question("  What did I SPEND\nin March?? ") == "what did i spend in march"
