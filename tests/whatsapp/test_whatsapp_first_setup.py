"""The first setup in the WhatsApp chat (D43): right after "setuju" opens a new account, the
language, the home currency and the time zone are asked as numbered lists, one reply per
answer, and a welcome closes it. "nanti" keeps the defaults, the zone following the currency;
an entry typed halfway is recorded as usual."""

import uuid

import pytest
from sqlalchemy import Row, select, update

from ava.agreement import CURRENT_VERSION
from ava.content.tables import entry_drafts, ledger_entries, users
from bot import replies
from whatsapp.first_setup import STEP_COUNT
from whatsapp.help_lines import ID as HELP_ID
from whatsapp.setup_lines import EN, ID, JA, SetupLines
from whatsapp.sign_up_lines import EN as SIGN_UP_EN
from whatsapp.sign_up_lines import ID as SIGN_UP_ID
from whatsapp.sign_up_lines import JA as SIGN_UP_JA
from whatsapp.sign_up_lines import SignUpLines

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import before_the_username_question
from ..support.whatsapp_talk import Talk, talk

ID_LANGUAGES = "1. English\n2. Bahasa Indonesia\n3. 日本語"
ID_CURRENCIES = "1. Rupiah (Rp)\n2. Yen (¥)"
ID_LANGUAGE_QUESTION = "\n".join(
    [
        ID.language_question.format(count=STEP_COUNT),
        ID_LANGUAGES,
        ID.reply_hint.format(later="nanti"),
    ]
)
ID_CURRENCY_QUESTION = "\n".join(
    [ID.currency_question, ID_CURRENCIES, ID.reply_hint.format(later="nanti")]
)
ID_ZONES = "1. WIB (Jakarta)\n2. WITA (Makassar)\n3. WIT (Jayapura)\n4. JST (Tokyo)"


def _zone_question(default: str) -> str:
    return "\n".join(
        [ID.zone_question.format(default=default), ID_ZONES, ID.reply_hint.format(later="nanti")]
    )


async def _joined(chat: Talk, lid: str) -> str:
    """A stranger shown the agreement who accepted it: their user id."""
    await chat.say(lid, "halo")
    await chat.say(lid, "setuju")
    return chat.newcomers.told[-1]


async def _person(databases: Databases, user_id: str) -> Row[*tuple[object, ...]]:
    async with databases.owner.connect() as connection:
        query = select(users).where(users.c.user_id == uuid.UUID(user_id))
        return (await connection.execute(query)).one()


async def _without_summaries(databases: Databases, user_id: str) -> None:
    """For a test that writes after the setup closed: if midnight passed since the account
    opened, the next reply would carry yesterday's summary too (bug 155)."""
    is_theirs = users.c.user_id == uuid.UUID(user_id)
    async with databases.owner.begin() as connection:
        await connection.execute(update(users).where(is_theirs).values(summary_enabled=False))


def _welcome(lines: SignUpLines, edit: str, help_word: str) -> str:
    return lines.welcome.format(edit=edit, help=help_word)


@pytest.mark.usefixtures("japanese_on")
async def test_setuju_asks_the_language_in_the_same_message(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        accepted = await chat.say(lid, "setuju")
    version = SIGN_UP_ID.accepted.format(version=CURRENT_VERSION)
    assert accepted == [f"{version}\n\n{ID_LANGUAGE_QUESTION}"]


async def test_the_currency_question_comes_in_the_language_just_chosen(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        [asked] = await chat.say(lid, "1")
    assert asked.startswith(EN.currency_question)
    assert asked.endswith(EN.reply_hint.format(later="later"))
    person = await _person(databases, user_id)
    assert (person.language, person.language_chosen) == ("en", True)  # kept at once


async def test_the_zone_question_follows_the_currency_with_its_zone_pre_picked(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _joined(chat, lid)
        await chat.say(lid, "2")  # Bahasa Indonesia
        [after_rupiah] = await chat.say(lid, "1")
    assert after_rupiah == _zone_question("WIB")


async def test_the_last_answer_saves_all_three_and_ends_with_the_welcome(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        [asked_currency] = await chat.say(lid, "2")
        [asked_zone] = await chat.say(lid, "2")
        closing = await chat.say(lid, "2")
    assert asked_currency == ID_CURRENCY_QUESTION
    assert asked_zone == _zone_question("JST")  # Yen points to Tokyo
    done = ID.done.format(language="Bahasa Indonesia", currency="Yen (¥)", zone="WITA")
    assert before_the_username_question(closing, "id") == [
        f"{done}\n\n{_welcome(SIGN_UP_ID, 'ubah', 'bantuan')}"
    ]
    person = await _person(databases, user_id)
    assert (person.language, person.home_currency) == ("id", "JPY")
    assert person.time_zone == "Asia/Makassar"
    assert person.setup_done_at is not None


async def test_nanti_at_the_zone_question_keeps_the_zone_of_the_currency(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        await chat.say(lid, "2")
        await chat.say(lid, "2")  # Yen
        closing = await chat.say(lid, "nanti")
    assert before_the_username_question(closing, "id") == [
        f"{ID.skipped}\n\n{_welcome(SIGN_UP_ID, 'ubah', 'bantuan')}"
    ]
    person = await _person(databases, user_id)
    assert (person.home_currency, person.time_zone) == ("JPY", "Asia/Tokyo")


async def test_an_entry_at_the_zone_question_keeps_the_zone_of_the_currency(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        await chat.say(lid, "2")
        await chat.say(lid, "2")  # Yen
        await chat.say(lid, "kopi 500")  # an entry closes the zone question
    person = await _person(databases, user_id)
    assert (person.home_currency, person.time_zone) == ("JPY", "Asia/Tokyo")


async def test_a_zone_typed_by_its_code_or_city_is_read_as_that_answer(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        await chat.say(lid, "2")
        await chat.say(lid, "1")
        await chat.say(lid, "jayapura")
    assert (await _person(databases, user_id)).time_zone == "Asia/Jayapura"


async def test_a_plain_amount_after_choosing_yen_is_read_in_yen(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _joined(chat, lid)
        await chat.say(lid, "2")
        await chat.say(lid, "2")
        answered = await chat.say(lid, "kopi 500")  # an entry closes the setup
    [card] = before_the_username_question(answered, "id")
    assert "¥500" in card


async def test_the_welcome_says_how_to_record_edit_ask_and_get_help() -> None:
    for lines in (SIGN_UP_ID, SIGN_UP_EN, SIGN_UP_JA):
        welcome = _welcome(lines, "EDIT", "HELP")
        assert "*kopi 35rb*" in welcome and "*EDIT*" in welcome and "*HELP*" in welcome


@pytest.mark.parametrize("word", ["nanti", "lewati"])  # the settings' skip, as "nanti" here
async def test_nanti_keeps_the_defaults_and_ends_with_the_welcome(
    databases: Databases, word: str
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        closing = await chat.say(lid, word)
    assert before_the_username_question(closing, "id") == [
        f"{ID.skipped}\n\n{_welcome(SIGN_UP_ID, 'ubah', 'bantuan')}"
    ]
    person = await _person(databases, user_id)
    assert (person.language, person.language_chosen, person.home_currency) == ("id", False, "IDR")
    assert person.time_zone == "Asia/Jakarta"
    assert person.setup_done_at is not None  # skipped, as Telegram's "Later": not asked again


@pytest.mark.usefixtures("japanese_on")
async def test_later_after_the_language_keeps_the_language_chosen(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        await chat.say(lid, "3")
        closing = await chat.say(lid, "あとで")
    welcome = _welcome(SIGN_UP_JA, "変更", "ヘルプ")
    assert before_the_username_question(closing, "ja") == [f"{JA.skipped}\n\n{welcome}"]
    person = await _person(databases, user_id)
    # No currency chosen: Ava's defaults, Rupiah and its zone, which agree.
    assert (person.language, person.home_currency, person.time_zone) == (
        "ja",
        "IDR",
        "Asia/Jakarta",
    )


@pytest.mark.usefixtures("japanese_on")
async def test_an_off_list_number_gets_the_list_again(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _joined(chat, lid)
        again = await chat.say(lid, "7")
        [asked] = await chat.say(lid, "2")
    assert again == [f"{ID.off_list.format(number=7)}\n\n{ID_LANGUAGE_QUESTION}"]
    assert asked == ID_CURRENCY_QUESTION  # still open: the next number answers it


async def test_a_message_that_is_not_an_answer_gets_the_list_again(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _joined(chat, lid)
        await chat.say(lid, "2")
        again = await chat.say(lid, "kucing")
    assert again == [f"{ID.not_an_answer}\n\n{ID_CURRENCY_QUESTION}"]


async def test_an_expense_typed_mid_setup_is_recorded_as_usual(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        await _without_summaries(databases, user_id)
        [card] = await chat.say(lid, "kopi 35rb")
        [saved] = await chat.say(lid, "ya")
    assert "Rp35.000" in card
    assert replies.LINES["id"].saved_heading in saved
    async with databases.owner.connect() as connection:
        assert len(list(await connection.execute(select(ledger_entries)))) == 1
    # Nothing was answered, so Telegram or the web may still offer the setup.
    assert (await _person(databases, user_id)).setup_done_at is None


async def test_an_expense_closes_the_setup_so_a_later_number_is_no_answer(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        await chat.say(lid, "1")  # English
        await chat.say(lid, "makan 20rb")
        await chat.say(lid, "batal")
        heard = await chat.say(lid, "2")
    assert not any(EN.done.split(":")[0] in text for text in heard)
    person = await _person(databases, user_id)
    assert (person.language, person.home_currency) == ("en", "IDR")


async def test_other_typed_words_are_answered_and_leave_the_setup_open(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _joined(chat, lid)
        [help_text] = await chat.say(lid, "bantuan")
        [asked] = await chat.say(lid, "2")
    assert help_text.startswith(HELP_ID.heading)
    assert asked == ID_CURRENCY_QUESTION


async def test_a_list_line_typed_back_answers_instead_of_making_a_draft(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        [asked] = await chat.say(lid, "2. Bahasa Indonesia")
    assert asked == ID_CURRENCY_QUESTION
    async with databases.owner.connect() as connection:
        assert list(await connection.execute(select(entry_drafts))) == []
    person = await _person(databases, user_id)
    assert (person.language, person.language_chosen) == ("id", True)


@pytest.mark.parametrize("lines", [ID, EN, JA])
def test_the_first_question_names_how_many_questions_the_setup_asks(lines: SetupLines) -> None:
    first = lines.language_question.format(count=STEP_COUNT)
    assert str(STEP_COUNT) in first and "{" not in first
