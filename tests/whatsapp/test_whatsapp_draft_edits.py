"""Editing a draft on WhatsApp (D109): "ubah" keeps the draft and the next message changes
its name, amount or category through the route Telegram's buttons use; "ya" saves it."""

from sqlalchemy import Row, func, select

from ava.content.category_tables import custom_categories
from ava.content.tables import entry_drafts, ledger_entries
from bot import replies
from bot.category_lines import ID as CATEGORY_ID
from whatsapp.edit_lines import EN as EDIT_EN
from whatsapp.edit_lines import ID as EDIT_ID
from whatsapp.lines import ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import connect_directly, connected_person, ready_person
from ..support.whatsapp_talk import talk


async def _saved(databases: Databases) -> list[tuple[str, int, str | None]]:
    """Every saved entry's name, amount and category."""
    async with databases.owner.connect() as connection:
        columns = (
            ledger_entries.c.transaction_name,
            ledger_entries.c.amount_minor,
            ledger_entries.c.category,
        )
        rows: list[Row[str, int, str | None]] = list(await connection.execute(select(*columns)))
    return [(row[0], row[1], row[2]) for row in rows]


async def _drafts_left(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.count()).select_from(entry_drafts)) or 0)


async def _edited(databases: Databases, entry: str, *messages: str) -> list[list[str]]:
    """The replies to `entry`, "ubah", then each message, then "ya"."""
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = [await chat.say(lid, text) for text in (entry, "ubah", *messages, "ya")]
    return heard


async def test_ubah_keeps_the_draft_and_lists_the_fields_and_numbered_categories(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        [asked] = await chat.say(lid, "ubah")
    assert asked.startswith(EDIT_ID.ask.format(cancel="batal"))
    assert "1. Makan" in asked and "2. Transport" in asked and asked.endswith(EDIT_ID.new_category)
    assert await _drafts_left(databases) == 1


async def test_a_bare_amount_changes_only_the_amount(databases: Databases) -> None:
    await _edited(databases, "kopi 35rb", "40rb")
    [(name, amount, category)] = await _saved(databases)
    assert (name.lower(), amount, category) == ("kopi", 40000, "Makan")


async def test_one_and_a_name_changes_only_the_name(databases: Databases) -> None:
    heard = await _edited(databases, "kopi 35rb", "1 McDonalds")
    assert "McDonalds" in heard[2][0] and "*ya*" in heard[2][0]
    assert await _saved(databases) == [("McDonalds", 35000, "Makan")]


async def test_three_and_a_list_number_changes_only_the_category(databases: Databases) -> None:
    await _edited(databases, "kopi 35rb", "3 2")
    [(_, amount, category)] = await _saved(databases)
    assert (amount, category) == (35000, "Transport")


async def test_three_and_a_word_of_a_built_in_files_under_it(databases: Databases) -> None:
    await _edited(databases, "parkir 5rb", "3 makanan")
    [(_, _, category)] = await _saved(databases)
    assert category == "Makan"


async def test_a_full_correction_in_the_cards_order_changes_all_three(
    databases: Databases,
) -> None:
    await _edited(databases, "kopi 35rb", "kopi latte 25rb belanja")
    assert await _saved(databases) == [("kopi latte", 25000, "Belanja")]


async def test_an_amount_first_correction_takes_a_known_category_at_the_end(
    databases: Databases,
) -> None:
    await _edited(databases, "parkir 5rb", "60rb nasi padang makan")
    assert await _saved(databases) == [("nasi padang", 60000, "Makan")]


async def test_an_unknown_category_is_offered_and_ya_makes_it_and_files_the_draft(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        [offered] = await chat.say(lid, "3 bisnis")
        made, card = await chat.say(lid, "ya")
        await chat.say(lid, "ya")
    assert offered == EDIT_ID.offer_category.format(name="bisnis", yes="ya")
    assert made == CATEGORY_ID.made.format(name="Bisnis") and "*ya*" in card
    [(_, amount, category)] = await _saved(databases)
    assert (amount, category) == (35000, "Bisnis")


async def test_an_unclear_amount_in_an_edit_lists_the_choices_to_pick_by_number(
    databases: Databases,
) -> None:
    heard = await _edited(databases, "kopi 35rb", "roti 25 makan", "2")
    assert heard[2][0].startswith(ID.pick_amount)
    assert await _saved(databases) == [("roti", 25000, "Makan")]


async def test_batal_during_an_edit_keeps_the_draft_and_shows_it_unchanged(
    databases: Databases,
) -> None:
    heard = await _edited(databases, "kopi 35rb", "batal")
    unchanged, card = heard[2]
    assert unchanged == EDIT_ID.unchanged and "*ya*" in card
    [(_, amount, _)] = await _saved(databases)
    assert amount == 35000


async def test_batal_right_after_an_edit_drops_the_draft_as_its_card_says(
    databases: Databases,
) -> None:
    heard = await _edited(databases, "kopi 35rb", "40rb", "batal")
    assert replies.LINES["id"].not_saved_heading in heard[3][0]
    assert heard[4] == [ID.nothing_open]
    assert await _saved(databases) == []


async def test_ya_during_an_edit_saves_the_draft_as_it_stands(databases: Databases) -> None:
    heard = await _edited(databases, "kopi 35rb")
    assert replies.LINES["id"].saved_heading in heard[2][0]
    [(_, amount, _)] = await _saved(databases)
    assert amount == 35000


async def test_a_second_quick_fix_right_after_an_edit_still_edits(databases: Databases) -> None:
    await _edited(databases, "kopi 35rb", "1 mcd", "2 50rb")
    assert await _saved(databases) == [("mcd", 50000, "Makan")]


async def test_a_new_entry_right_after_an_edit_is_read_as_an_entry(databases: Databases) -> None:
    await _edited(databases, "kopi 35rb", "40rb", "bensin 50rb")
    [(name, amount, category)] = await _saved(databases)
    assert (name.lower(), amount, category) == ("bensin", 50000, "Transport")


async def test_one_with_a_dot_and_a_name_renames_without_touching_the_amount(
    databases: Databases,
) -> None:
    await _edited(databases, "kopi 35rb", "1. kopi susu")
    assert await _saved(databases) == [("kopi susu", 35000, "Makan")]


async def test_jadi_before_an_amount_changes_only_the_amount(databases: Databases) -> None:
    await _edited(databases, "kopi 35rb", "jadi 25rb")
    [(name, amount, category)] = await _saved(databases)
    assert (name.lower(), amount, category) == ("kopi", 25000, "Makan")


async def test_three_and_a_superscript_two_files_under_the_second_category(
    databases: Databases,
) -> None:
    await _edited(databases, "kopi 35rb", "3 \u00b2")
    [(_, _, category)] = await _saved(databases)
    assert category == "Transport"
    async with databases.owner.connect() as connection:
        assert list(await connection.execute(select(custom_categories))) == []  # none made


async def test_a_message_with_a_half_right_after_an_edit_is_read_as_with_no_edit_open(
    databases: Databases,
) -> None:
    chicken = "ayam \u00bd kg 30rb"  # "½" is refused as an amount, as an entry too
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        with_no_edit = await chat.say(lid, chicken)
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        await chat.say(lid, "40rb")  # applied: a quick fix may follow
        right_after = await chat.say(lid, chicken)
    assert right_after == with_no_edit != [replies.LINES["id"].amount_not_read]


async def test_an_applied_change_says_the_edit_is_still_open_and_how_to_save(
    databases: Databases,
) -> None:
    user_id = await ready_person(databases.app, language="en")
    lid = new_lid()
    await connect_directly(databases.app, user_id, lid)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "edit")
        [card] = await chat.say(lid, "40rb")
    assert card.endswith(f"\n\n{EDIT_EN.still_open.format(yes='yes')}")  # in their language
    assert card.count("*yes*") == 1  # the card's usual reply line gives way (bug hunt 115)
