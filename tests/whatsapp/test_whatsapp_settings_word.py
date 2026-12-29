"""The settings word (D113): the first setup's questions again, with the values now, saved
only at the end. Every question has a way to keep its value ("lewati") and a way out
("batal", an entry, a pause), none of which changes anything; a currency change follows the
web's Account page: only new entries follow it."""

import uuid

import httpx
import pytest
from sqlalchemy import Row, select, update

from ava.content.tables import ledger_entries, users
from ava_client import AvaClient
from whatsapp.chat_state import SETUP_QUESTION_SECONDS, ChatState, SetupQuestion
from whatsapp.help_lines import ID as HELP_ID
from whatsapp.settings_change import question_text
from whatsapp.settings_lines import ID, JA
from whatsapp.setup_lines import ID as SETUP_ID

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

# Places on the lists, as the first setup orders them (bot/setup.py).
INDONESIAN, JAPANESE = "2", "3"
YEN = "2"
WITA, JST = "2", "4"
# A connected test person's values (whatsapp_people.py): its zone is the column's default,
# UTC, which the setup doesn't offer ("" here, "another zone" in the chat).
NOW_ID = ("id", "IDR", "")


async def _row(databases: Databases, user_id: uuid.UUID) -> Row[*tuple[object, ...]]:
    async with databases.owner.connect() as connection:
        query = select(
            users.c.language, users.c.language_chosen, users.c.home_currency, users.c.time_zone
        ).where(users.c.user_id == user_id)
        return (await connection.execute(query)).one()


async def _values(databases: Databases, user_id: uuid.UUID) -> tuple[object, ...]:
    row = await _row(databases, user_id)
    return row.language, row.home_currency, row.time_zone


@pytest.mark.parametrize("word", ["pengaturan", "Pengaturan", "/settings", "settings", "設定"])
async def test_the_settings_word_asks_the_language_with_the_value_now(
    databases: Databases, word: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [asked] = await chat.say(lid, word)
    assert asked == question_text(SetupQuestion(0.0, "id", current=NOW_ID))
    assert "Sekarang: Bahasa Indonesia" in asked


async def test_the_zone_question_shows_the_zone_now(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(time_zone="Asia/Tokyo")
        )
    async with talk(databases.app) as chat:
        for answer in ("pengaturan", "lewati"):
            await chat.say(lid, answer)
        [zone] = await chat.say(lid, "lewati")
    assert zone.split("\n")[0].endswith("Sekarang: JST (Tokyo).")


@pytest.mark.usefixtures("japanese_on")
async def test_three_answers_change_language_currency_and_zone_at_the_end(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "pengaturan")
        [currency] = await chat.say(lid, JAPANESE)
        [zone] = await chat.say(lid, YEN)
        unchanged_before_the_end = await _values(databases, user_id)
        [saved] = await chat.say(lid, JST)
    assert currency.startswith("⚙️ 設定 2/3")  # the next questions follow the language chosen
    assert zone.split("\n")[0].endswith(f"現在：{JA.no_zone}。")  # the zone's value now
    assert unchanged_before_the_end == ("id", "IDR", "UTC")
    assert saved == JA.saved.format(language="日本語", currency="円 (¥)", zone="JST (東京)")
    assert await _values(databases, user_id) == ("ja", "JPY", "Asia/Tokyo")


async def test_lewati_keeps_every_value_and_changes_nothing(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    before = await _row(databases, user_id)
    async with talk(databases.app) as chat:
        await chat.say(lid, "pengaturan")
        await chat.say(lid, "lewati")
        await chat.say(lid, "lewati")
        [done] = await chat.say(lid, "lewati")
    assert done == ID.unchanged
    assert await _row(databases, user_id) == before


async def test_only_the_values_changed_are_saved(databases: Databases) -> None:
    """A kept language isn't marked chosen, as it would be if it were sent."""
    user_id, lid = await connected_person(databases.app)
    chosen_before = (await _row(databases, user_id)).language_chosen
    async with talk(databases.app) as chat:
        await chat.say(lid, "pengaturan")
        await chat.say(lid, "lewati")
        await chat.say(lid, "lewati")
        [saved] = await chat.say(lid, WITA)
    assert saved == ID.saved.format(
        language="Bahasa Indonesia", currency="Rupiah (Rp)", zone="WITA (Makassar)"
    )
    row = await _row(databases, user_id)
    assert (row.language, row.home_currency, row.time_zone) == ("id", "IDR", "Asia/Makassar")
    assert row.language_chosen == chosen_before


async def test_a_language_picked_by_number_is_chosen_even_when_it_is_the_same(
    databases: Databases,
) -> None:
    """After the first setup's "nanti" the language isn't chosen, so Telegram may prefer its
    own; picking it here, even unchanged, says it was chosen (bug hunt 121)."""
    user_id, lid = await connected_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(language_chosen=False)
        )
    async with talk(databases.app) as chat:
        for answer in ("pengaturan", INDONESIAN, "lewati"):
            await chat.say(lid, answer)
        [saved] = await chat.say(lid, "lewati")
    assert saved.startswith(ID.saved.split("{")[0])
    row = await _row(databases, user_id)
    assert (row.language, row.language_chosen) == ("id", True)


@pytest.mark.parametrize("answered", [0, 1, 2])
async def test_batal_at_any_question_leaves_with_nothing_changed(
    databases: Databases, answered: int
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "pengaturan")
        for answer in (INDONESIAN, YEN)[:answered]:
            await chat.say(lid, answer)
        [left] = await chat.say(lid, "batal")
        [after] = await chat.say(lid, "lewati")
    assert left == ID.cancelled
    assert after.startswith(HELP_ID.heading)  # no question open any more
    assert await _values(databases, user_id) == ("id", "IDR", "UTC")


async def test_an_entry_closes_the_settings_unchanged_and_is_recorded_as_usual(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "pengaturan")
        await chat.say(lid, JAPANESE)
        closed, card = await chat.say(lid, "kopi 35rb")
    assert closed == ID.cancelled
    assert "kopi" in card and "Rp35.000" in card
    assert await _values(databases, user_id) == ("id", "IDR", "UTC")


@pytest.mark.parametrize(
    ("text", "problem"),
    [("7", SETUP_ID.off_list.format(number=7)), ("hmm", SETUP_ID.not_an_answer)],
)
async def test_a_reply_off_the_list_asks_the_same_question_again(
    databases: Databases, text: str, problem: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [asked] = await chat.say(lid, "pengaturan")
        [again] = await chat.say(lid, text)
    assert again == f"{problem}\n\n{asked}"


async def test_help_mid_settings_is_answered_and_the_question_stays_open(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "pengaturan")
        [help_text] = await chat.say(lid, "bantuan")
        [next_question] = await chat.say(lid, "lewati")
    assert help_text.startswith(HELP_ID.heading)
    assert next_question.startswith("⚙️ Pengaturan 2/3")
    assert "*pengaturan*" in help_text and "*lewati*" in help_text
    assert await _values(databases, user_id) == ("id", "IDR", "UTC")


async def test_a_refused_save_says_so_and_changes_nothing(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def refuse(_client: AvaClient, user_id: str, _choices: object) -> None:
        request = httpx.Request("PUT", f"http://ava/v1/people/{user_id}/setup")
        raise httpx.HTTPStatusError("refused", request=request, response=httpx.Response(503))

    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "pengaturan")
        await chat.say(lid, "lewati")
        await chat.say(lid, YEN)
        monkeypatch.setattr(AvaClient, "save_setup", refuse)
        [refused] = await chat.say(lid, "lewati")
    assert refused == ID.not_saved.format(settings="pengaturan")
    assert await _values(databases, user_id) == ("id", "IDR", "UTC")


async def test_a_currency_change_leaves_past_entries_in_their_currency(
    databases: Databases,
) -> None:
    """As the web's Account page: only new entries follow it, nothing is converted (D39)."""
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ya")
        for answer in ("pengaturan", "lewati", YEN, "lewati"):
            await chat.say(lid, answer)
        [card] = await chat.say(lid, "teh 500")
    async with databases.owner.connect() as connection:
        kept = (await connection.execute(select(ledger_entries.c.currency))).scalars().all()
    assert kept == ["IDR"]
    assert "¥500" in card


async def test_a_settings_question_closes_after_ten_minutes() -> None:
    now = [1000.0]
    state = ChatState(clock=lambda: now[0])
    state.ask_setup("person", SetupQuestion(now[0], "id", current=NOW_ID))
    now[0] += SETUP_QUESTION_SECONDS
    assert state.setup_of("person") is None


async def test_settings_mid_name_wait_leave_the_amount_waiting(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
        await chat.say(lid, "pengaturan")
        await chat.say(lid, "batal")  # leaves the settings, not the amount
        [card] = await chat.say(lid, "kopi")
    assert "kopi" in card
