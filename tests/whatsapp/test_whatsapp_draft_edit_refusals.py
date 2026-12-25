"""What an edit after "ubah" (D109) does when it can't change the draft: the draft is gone,
the edit can't be read, or nobody has a draft to edit. Each says why and leaves a way on."""

import uuid

from sqlalchemy import delete, func, select

from ava.content.tables import entry_drafts, ledger_entries
from bot import replies
from whatsapp.edit_lines import ID as EDIT_ID
from whatsapp.lines import ID

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.whatsapp_fixtures import new_lid, photo_event
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

BOT = replies.LINES["id"]


async def _saved_amounts(databases: Databases) -> list[int]:
    async with databases.owner.connect() as connection:
        return list(await connection.scalars(select(ledger_entries.c.amount_minor)))


async def _only_draft_id(databases: Databases) -> uuid.UUID:
    async with databases.owner.connect() as connection:
        return (await connection.scalars(select(entry_drafts.c.draft_id))).one()


async def test_an_edit_after_the_draft_was_saved_on_the_web_says_it_is_gone(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        draft_id = await _only_draft_id(databases)
        confirmed = await chat.ava.post(
            f"/v1/entries/drafts/{draft_id}/confirm",
            json={"user_id": str(user_id)},
            headers=headers(),
        )
        assert confirmed.status_code == 200, confirmed.text
        [gone] = await chat.say(lid, "40rb")
        after = await chat.say(lid, "ya")
    # As Telegram's buttons say: Ava's change route doesn't tell what became of it (D37).
    assert gone == BOT.draft_gone
    assert after == [ID.nothing_open]
    assert await _saved_amounts(databases) == [35000]


async def test_an_edit_after_the_draft_ran_out_says_it_is_gone(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        async with databases.owner.begin() as connection:
            await connection.execute(delete(entry_drafts))
        assert await chat.say(lid, "40rb") == [BOT.draft_gone]
        [card] = await chat.say(lid, "bensin 50rb")  # the edit ended with its draft
    assert "*ya*" in card


async def test_a_category_number_off_the_list_asks_again_with_the_list(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        [off_list] = await chat.say(lid, "3 99")
        await chat.say(lid, "3 1")
        await chat.say(lid, "ya")
    assert off_list.startswith(EDIT_ID.off_list.format(number="99"))
    assert "1. Makan" in off_list
    assert await _saved_amounts(databases) == [35000]


async def test_one_alone_asks_for_the_name_and_changes_nothing(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        assert await chat.say(lid, "1") == [EDIT_ID.empty_name]
        [card] = await chat.say(lid, "1 roti")  # the edit stayed open
    assert "roti" in card


async def test_a_zero_or_negative_amount_is_refused_and_the_edit_stays_open(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        zero = await chat.say(lid, "0")
        negative = await chat.say(lid, "-5rb")
        await chat.say(lid, "40rb")
        await chat.say(lid, "ya")
    assert zero == [BOT.amount_not_read] and negative == [BOT.amount_not_read]
    assert await _saved_amounts(databases) == [40000]


async def test_a_message_that_is_no_edit_asks_again_with_examples(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        assert await chat.say(lid, "mcdonalds") == [EDIT_ID.not_read.format(cancel="batal")]


async def test_ubah_with_no_draft_waiting_says_so(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        assert await chat.say(lid, "ubah") == [ID.nothing_open]


async def test_a_photo_during_an_edit_drafts_its_own_entry_and_ends_the_edit(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        [card] = await chat.send(photo_event(lid, "bensin 50rb", "image/jpeg"))
        [new_card] = await chat.say(lid, "parkir 5rb")  # no edit open: a new entry
    assert "*ya*" in card and "*ya*" in new_card
    async with databases.owner.connect() as connection:
        drafts = await connection.scalar(select(func.count()).select_from(entry_drafts))
    assert drafts == 3  # kopi, the photo's and parkir: none of them edited into another


async def test_a_stranger_typing_ubah_gets_the_agreement_not_an_edit(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        heard = await chat.say(new_lid(), "ubah")
    assert heard and not any(EDIT_ID.categories in each for each in heard)
    async with databases.owner.connect() as connection:
        assert await connection.scalar(select(func.count()).select_from(entry_drafts)) == 0


async def test_ya_while_an_edits_amount_is_unclear_asks_for_the_number_again(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        [choices] = await chat.say(lid, "25")
        assert await chat.say(lid, "ya") == [choices]
        await chat.say(lid, "2")
        await chat.say(lid, "ya")
    assert await _saved_amounts(databases) == [25000]


async def test_a_new_name_with_a_card_number_is_refused_and_the_edit_stays_open(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        assert await chat.say(lid, "1 kartu 4111111111111111") == [BOT.sensitive]  # bug 124
        await chat.say(lid, "1 kopi susu")
        await chat.say(lid, "ya")
    async with databases.owner.connect() as connection:
        names = list(await connection.scalars(select(ledger_entries.c.transaction_name)))
    assert names == ["kopi susu"]


async def test_a_superscript_digit_as_a_category_number_is_answered_not_a_crash(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        assert await chat.say(lid, "3 ²")  # int("²") fails though "²".isdigit() is true
