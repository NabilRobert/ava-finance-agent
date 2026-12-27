"""Shared category words (src/ava/entries/shared_words.py, D81): a word 3 or more different
people filed under the same built-in spending category is used for everyone before the
model's guess; fewer people, own categories and ties never are."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select

from ava.content.tables import category_words, shared_category_words, users
from ava.entries.shared_words import rebuild_shared_words
from ava.metadata.vocabulary import ApprovalStatus, TaughtBy
from ava.people.businesses import create_business

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client
from ...support.category_client import FakeCategoriser, draft_entry, services_for

NOW = datetime(2027, 1, 10, 3, tzinfo=UTC)


async def _taught(
    databases: Databases,
    word: str,
    category: str,
    people: int,
    taught_by: TaughtBy = TaughtBy.CORRECTION,
) -> list[uuid.UUID]:
    """`people` different people each filed `word` under `category`."""
    owners = [await add_person(databases.app) for _ in range(people)]
    async with databases.owner.begin() as connection:
        for owner_id in owners:
            await connection.execute(
                category_words.insert().values(
                    owner_kind="user",
                    owner_id=owner_id,
                    word=word,
                    category=category,
                    taught_by=taught_by,
                    updated_at=NOW,
                )
            )
    return owners


async def _rebuild(databases: Databases) -> dict[str, str]:
    async with databases.owner.begin() as connection:
        await rebuild_shared_words(connection, NOW)
        rows = await connection.execute(
            select(shared_category_words.c.word, shared_category_words.c.category)
        )
        return dict(rows.all())


async def test_a_word_three_people_agree_on_is_shared(databases: Databases) -> None:
    await _taught(databases, "mixue", "Makan", 3)
    assert await _rebuild(databases) == {"mixue": "Makan"}


async def test_kept_guesses_never_count_toward_the_shared_words(databases: Databases) -> None:
    await _taught(databases, "mixue", "Makan", 3, TaughtBy.GUESS)
    assert await _rebuild(databases) == {}


async def test_two_people_aren_t_enough(databases: Databases) -> None:
    await _taught(databases, "mixue", "Makan", 2)
    assert await _rebuild(databases) == {}


async def test_a_person_s_own_category_is_never_shared(databases: Databases) -> None:
    await _taught(databases, "arisan", "Arisan Ibu", 4)  # a custom category (D60)
    assert await _rebuild(databases) == {}


async def test_the_category_most_people_chose_wins_and_a_tie_shares_nothing(
    databases: Databases,
) -> None:
    await _taught(databases, "gojek", "Transport", 4)
    await _taught(databases, "gojek", "Makan", 3)
    await _taught(databases, "indomaret", "Belanja", 3)
    await _taught(databases, "indomaret", "Makan", 3)
    assert await _rebuild(databases) == {"gojek": "Transport"}


async def test_a_deleted_person_s_words_drop_out_at_the_next_rebuild(databases: Databases) -> None:
    owners = await _taught(databases, "mixue", "Makan", 3)
    await _rebuild(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            delete(category_words).where(category_words.c.owner_id == owners[0])
        )
        await connection.execute(delete(users).where(users.c.user_id == owners[0]))
    assert await _rebuild(databases) == {}


async def test_a_shared_word_places_a_newcomer_s_entry_without_the_model(
    databases: Databases,
) -> None:
    await _taught(databases, "mixue", "Makan", 3)
    await _rebuild(databases)
    newcomer, model = await add_person(databases.app), FakeCategoriser("Hiburan")
    async with ava_client(databases.app, services_for(model)) as client:
        draft = await draft_entry(client, newcomer, "mixue 25rb")
    assert draft["category"] == "Makan"
    assert model.asked == []


async def test_a_person_s_own_word_still_wins_over_a_shared_one(databases: Databases) -> None:
    await _taught(databases, "mixue", "Makan", 3)
    await _rebuild(databases)
    me = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            category_words.insert().values(
                owner_kind="user", owner_id=me, word="mixue", category="Hiburan", updated_at=NOW
            )
        )
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        draft = await draft_entry(client, me, "mixue 25rb")
    assert draft["category"] == "Hiburan"


async def test_one_person_with_two_businesses_is_still_one_person(databases: Databases) -> None:
    """Bug 65: a business's words come from its members, so only people count."""
    rina = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        shop = await create_business(connection, rina, "Toko Rina", NOW, ApprovalStatus.PENDING)
        stall = await create_business(connection, rina, "Warung Rina", NOW, ApprovalStatus.PENDING)
        for kind, owner_id in (("user", rina), ("business", shop), ("business", stall)):
            await connection.execute(
                category_words.insert().values(
                    owner_kind=kind, owner_id=owner_id, word="dokterrina",
                    category="Kesehatan", updated_at=NOW,
                )
            )  # fmt: skip
    assert await _rebuild(databases) == {}
