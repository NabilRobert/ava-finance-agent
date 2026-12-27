"""Learning from the model's guesses the person keeps (D123), beside their own corrections.

The model is a fake that records what it was asked, so no test reaches a real one. Every
name is made up, and none is on the starter lists, so only learning can place it.
"""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
from sqlalchemy import select

from ava.content.tables import category_words
from ava.deletion.owners import GRACE_PERIOD, purge_due_deletions, request_deletion
from ava.entries.file_store import FileStore
from ava.entries.taught_words import learn_kept_guess, remember_category, words_of
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind, TaughtBy

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.category_client import FakeCategoriser, confirm_draft, draft_entry, services_for


async def _taught(databases: Databases, owner_id: uuid.UUID) -> dict[str, tuple[str, TaughtBy]]:
    async with databases.owner.connect() as connection:
        rows = await connection.execute(
            select(
                category_words.c.word, category_words.c.category, category_words.c.taught_by
            ).where(category_words.c.owner_id == owner_id)
        )
        return {word: (category, TaughtBy(by)) for word, category, by in rows.all()}


async def _keep(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> None:
    """Drafts the message and saves it as Yosan filed it."""
    draft = await draft_entry(client, user_id, text)
    await confirm_draft(client, user_id, draft["draft_id"])


async def test_a_kept_guess_files_the_same_name_without_the_model(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Hiburan")
    async with ava_client(databases.app, services_for(model)) as client:
        await _keep(client, user_id, "avengers doomsday 48rb")
        later = await draft_entry(client, user_id, "avengers doomsday 50rb")
    assert later["category"] == "Hiburan"
    assert model.asked == ["avengers doomsday"]


async def test_one_kept_guess_teaches_the_whole_name_not_its_words(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Hiburan")
    async with ava_client(databases.app, services_for(model)) as client:
        await _keep(client, user_id, "avengers doomsday 48rb")
        await draft_entry(client, user_id, "avengers endgame 50rb")
    assert model.asked == ["avengers doomsday", "avengers endgame"]
    assert await _taught(databases, user_id) == {
        "avengers doomsday": ("Hiburan", TaughtBy.GUESS),
    }


async def test_two_kept_names_that_agree_teach_their_shared_word(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Hiburan")
    async with ava_client(databases.app, services_for(model)) as client:
        await _keep(client, user_id, "avengers doomsday 48rb")
        await _keep(client, user_id, "avengers endgame 50rb")
        later = await draft_entry(client, user_id, "avengers secret wars 55rb")
    assert later["category"] == "Hiburan"
    assert model.asked == ["avengers doomsday", "avengers endgame"]
    assert (await _taught(databases, user_id))["avengers"] == ("Hiburan", TaughtBy.GUESS)


async def test_kept_names_in_different_categories_teach_no_word(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Hiburan")
    async with ava_client(databases.app, services_for(model)) as client:
        await _keep(client, user_id, "avengers doomsday 48rb")
        model.category = "Belanja"
        await _keep(client, user_id, "avengers figurine 150rb")
    assert "avengers" not in await _taught(databases, user_id)


async def test_lainnya_is_never_learned_from_a_guess(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser("Lainnya"))) as client:
        await _keep(client, user_id, "avengers doomsday 48rb")
    assert await _taught(databases, user_id) == {}


async def test_a_changed_guess_is_a_correction(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser("Belanja"))) as client:
        draft = await draft_entry(client, user_id, "avengers doomsday 48rb")
        await confirm_draft(client, user_id, draft["draft_id"], category="Hiburan")
    assert await _taught(databases, user_id) == {
        "avengers doomsday": ("Hiburan", TaughtBy.CORRECTION),
        "avengers": ("Hiburan", TaughtBy.CORRECTION),
        "doomsday": ("Hiburan", TaughtBy.CORRECTION),
    }


async def test_a_correction_replaces_a_kept_guess(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser("Hiburan"))) as client:
        await _keep(client, user_id, "avengers doomsday 48rb")
        again = await draft_entry(client, user_id, "avengers doomsday 50rb")
        await confirm_draft(client, user_id, again["draft_id"], category="Belanja")
        later = await draft_entry(client, user_id, "avengers doomsday 52rb")
    assert later["category"] == "Belanja"


async def test_a_kept_guess_never_replaces_a_correction(databases: Databases) -> None:
    owner = Owner(kind=OwnerKind.USER, owner_id=await add_person(databases.app))
    async with databases.owner.begin() as connection:
        await remember_category(connection, owner, "avengers doomsday", "Belanja")
        await learn_kept_guess(connection, owner, "avengers doomsday", "Hiburan")
    taught = await _taught(databases, owner.owner_id)
    assert taught["avengers doomsday"] == ("Belanja", TaughtBy.CORRECTION)


async def test_a_correction_comes_before_a_kept_guess(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Hiburan")
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with databases.owner.begin() as connection:
        await learn_kept_guess(connection, owner, "avengers doomsday", "Hiburan")
        await remember_category(connection, owner, "doomsday", "Belanja")
    async with ava_client(databases.app, services_for(model)) as client:
        later = await draft_entry(client, user_id, "avengers doomsday 50rb")
    assert later["category"] == "Belanja"


async def test_what_one_person_keeps_stays_theirs(databases: Databases) -> None:
    keeper, other = await add_person(databases.app), await add_person(databases.app)
    model = FakeCategoriser("Hiburan")
    async with ava_client(databases.app, services_for(model)) as client:
        await _keep(client, keeper, "avengers doomsday 48rb")
        await draft_entry(client, other, "avengers doomsday 48rb")
    assert model.asked == ["avengers doomsday", "avengers doomsday"]


async def test_a_japanese_name_is_learned(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Hiburan")
    async with ava_client(databases.app, services_for(model)) as client:
        await _keep(client, user_id, "アクスタ 1500円")
        later = await draft_entry(client, user_id, "あくすた 1800円")  # hiragana, same word
    assert later["category"] == "Hiburan"
    assert model.asked == ["アクスタ"]


def test_japanese_words_are_kept_whole() -> None:
    assert words_of("コンビニ弁当") == ["コンビニ弁当"]
    assert words_of("推し グッズ") == ["推シ", "グッズ"]


async def test_a_guess_for_a_bare_amount_s_name_is_learned(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Hiburan")
    async with ava_client(databases.app, services_for(model)) as client:
        waiting = await draft_entry(client, user_id, "48rb")
        named = await draft_entry(client, user_id, "avengers doomsday")
        await confirm_draft(client, user_id, named["draft_id"])
    assert waiting["status"] == "needs_name"
    assert (await _taught(databases, user_id))["avengers doomsday"][1] is TaughtBy.GUESS


async def test_a_guess_on_a_form_entry_is_learned(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    body = {
        "user_id": str(user_id),
        "transaction_name": "Avengers Doomsday",
        "amount_minor": 48000,
        "occurred_on": "2026-12-05",
    }
    async with ava_client(databases.app, services_for(FakeCategoriser("Hiburan"))) as client:
        draft = (await client.post("/v1/entries/drafts/form", json=body, headers=headers())).json()
        await confirm_draft(client, user_id, draft["draft_id"])
    assert (await _taught(databases, user_id))["avengers doomsday"] == ("Hiburan", TaughtBy.GUESS)


async def test_deleting_a_business_forgets_its_kept_guesses(
    databases: Databases, tmp_path: Path
) -> None:
    business_id = uuid.uuid4()
    user_id = await add_person(databases.app, business_id)
    body = {"user_id": str(user_id), "business_id": str(business_id), "text": "avengers 48rb"}
    async with ava_client(databases.app, services_for(FakeCategoriser("Hiburan"))) as client:
        response = await client.post("/v1/entries/drafts", json=body, headers=headers())
        confirm = {"user_id": str(user_id), "business_id": str(business_id)}
        url = f"/v1/entries/drafts/{response.json()['draft_id']}/confirm"
        await client.post(url, json=confirm, headers=headers())
    assert await _taught(databases, business_id) == {"avengers": ("Hiburan", TaughtBy.GUESS)}
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        await request_deletion(
            connection, Owner(kind=OwnerKind.BUSINESS, owner_id=business_id), now
        )
    await purge_due_deletions(databases.owner, now + GRACE_PERIOD * 2, FileStore(tmp_path))
    assert await _taught(databases, business_id) == {}
