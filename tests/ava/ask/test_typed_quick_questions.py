"""Bug hunt 161: a typed quick word ("bulan ini", "per kategori?") gets the reply its button
or chip gets, by code, on every chat. After a turn that wasn't a quick question it still goes
to the model, as it may lean on that turn ("berapa pengeluaran kopi?", then "bulan ini?")."""

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.quick_questions import QUICK_QUESTIONS
from ava.content.category_tables import custom_categories
from ava.content.tables import ledger_entries, users
from ava.metadata.vocabulary import EntryDirection
from ava.parsing.typed_words import QuickKind, WordLanguage, quick_word_of

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import services_with
from .test_ask_fixed_replies import counting_model

TYPED: list[tuple[str, QuickKind, WordLanguage]] = [
    ("bulan ini", "this_month", "id"),
    ("Bulan ini?", "this_month", "id"),
    ("sisa？", "left", "id"),
    ("per kategori ?", "by_category", "id"),
    ("this month?", "this_month", "en"),
    ("What's left", "left", "en"),
    ("by category", "by_category", "en"),
    ("今月？", "this_month", "ja"),
    ("残り", "left", "ja"),
    ("カテゴリ別", "by_category", "ja"),
]


@dataclass(frozen=True)
class Replied:
    text: str
    model_calls: list[str]


@dataclass(frozen=True)
class Asker:
    """One person (or one business's member) asking, in a chat with no earlier turns
    unless `channel` is set: Ask remembers a thread per channel (D37)."""

    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    channel: str | None = None


async def _person(
    databases: Databases, language: str = "id", home: str = "IDR", spent: int = 25_000
) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(language=language, home_currency=home)
        )
        if spent:
            await _spend(connection, user_id, False, spent, home)
    return user_id


async def _spend(
    connection: AsyncConnection, owner: uuid.UUID, is_business: bool, amount: int, home: str
) -> None:
    """One entry today; an entry has one owner, the person or the business."""
    await connection.execute(
        ledger_entries.insert().values(
            entry_id=uuid.uuid4(),
            user_id=None if is_business else owner,
            business_id=owner if is_business else None,
            transaction_name="Kopi",
            amount_minor=amount,
            currency=home,
            occurred_on=datetime.now(UTC).date(),
            category="Makan",
        )
    )


async def _ask_all(databases: Databases, asker: Asker, *questions: str) -> list[Replied]:
    """Each question in turn, in one client; returns what each one got."""
    replies: list[Replied] = []
    calls: list[str] = []
    async with ava_client(databases.app, services_with(counting_model(calls))) as client:
        for question in questions:
            before = len(calls)
            body: dict[str, str] = {"user_id": str(asker.user_id), "question": question}
            if asker.business_id is not None:
                body["business_id"] = str(asker.business_id)
            if asker.channel is not None:
                body["channel"] = asker.channel
            response = await client.post("/v1/questions", json=body, headers=headers())
            assert response.status_code == 200, response.text
            events = [json.loads(line) for line in response.text.splitlines()]
            text = "".join(event.get("text", "") for event in events if event["type"] == "text")
            replies.append(Replied(text, calls[before:]))
    return replies


@pytest.mark.parametrize(("typed", "kind", "language"), TYPED)
async def test_a_typed_quick_word_gets_its_buttons_reply_with_no_model(
    databases: Databases, typed: str, kind: QuickKind, language: WordLanguage
) -> None:
    asker = Asker(await _person(databases, language))
    tapped = QUICK_QUESTIONS[kind][language].question

    by_word, by_button = await _ask_all(databases, asker, typed, tapped)

    assert by_word == by_button
    assert by_word.model_calls == []


async def test_a_quick_word_typed_in_another_language_asks_in_the_persons_own(
    databases: Databases,
) -> None:
    """The button is labelled in the person's language; a typed word in any of the three
    asks the same question, as WhatsApp's words do."""
    asker = Asker(await _person(databases, "id"))

    by_word, by_button = await _ask_all(databases, asker, "this month", "pengeluaran bulan ini")

    assert by_word == by_button


async def test_a_yen_home_gets_its_buttons_reply_in_yen(databases: Databases) -> None:
    asker = Asker(await _person(databases, "ja", home="JPY", spent=1_200))

    by_word, by_button = await _ask_all(databases, asker, "今月", "今月の支出")

    assert by_word == by_button
    assert "¥1,200" in by_word.text


async def test_a_person_with_no_entries_gets_the_buttons_nothing_noted_line(
    databases: Databases,
) -> None:
    asker = Asker(await _person(databases, spent=0))

    by_word, by_button = await _ask_all(databases, asker, "bulan ini?", "pengeluaran bulan ini")

    assert by_word == by_button
    assert by_word.text.startswith("Belum ada pengeluaran")


async def test_a_business_chat_gets_the_businesss_figures(databases: Databases) -> None:
    business_id = uuid.uuid4()
    member = await add_person(databases.app, business_id=business_id)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == member).values(language="id")
        )
        await _spend(connection, business_id, True, 75_000, "IDR")
    asker = Asker(member, business_id)

    by_word, by_button = await _ask_all(databases, asker, "Bulan ini", "pengeluaran bulan ini")

    assert by_word == by_button
    assert "Rp75.000" in by_word.text
    assert by_word.model_calls == []


async def test_an_own_category_called_like_a_quick_word_reads_as_the_button_does(
    databases: Databases,
) -> None:
    """With a category called "Bulan ini", the button's "pengeluaran bulan ini" is no plain
    question either (is it the category or the month?), so both go to the model."""
    user_id = await _person(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            custom_categories.insert().values(
                category_id=uuid.uuid4(),
                owner_kind="user",
                owner_id=user_id,
                name="Bulan ini",
                direction=EntryDirection.SPENDING,
                colour="#000000",
                icon="tag",
                created_at=datetime.now(UTC),
            )
        )

    by_word, by_button = await _ask_all(
        databases, Asker(user_id), "bulan ini", "pengeluaran bulan ini"
    )

    assert by_word == by_button
    assert by_word.model_calls == ["called"]


@pytest.mark.parametrize(
    ("earlier", "typed"),
    [
        # Code can't answer the first ("sebelum" changes it), so there is no recipe for
        # "bulan ini?" to follow up.
        ("berapa pengeluaran kopi sebelum desember?", "bulan ini?"),
        ("pengeluaran november", "per kategori"),
    ],
)
async def test_a_quick_word_after_another_question_goes_to_the_model_with_it(
    databases: Databases, earlier: str, typed: str
) -> None:
    """ "pengeluaran november" is a plain question too, but "per kategori" after it means
    November, so only a quick question as the last turn lets code answer."""
    asker = Asker(await _person(databases), channel="telegram")

    _, follow_up = await _ask_all(databases, asker, earlier, typed)

    assert follow_up.model_calls == ["called"]


async def test_quick_words_typed_one_after_another_are_all_answered_by_code(
    databases: Databases,
) -> None:
    asker = Asker(await _person(databases), channel="telegram")

    replies = await _ask_all(databases, asker, "bulan ini", "per kategori", "sisa?")

    assert [reply.model_calls for reply in replies] == [[], [], []]


@pytest.mark.parametrize(
    "last_turn",
    [
        "pengeluaran bulan ini",
        "Bulan ini?",
        "spending this month",
        "今月のカテゴリ別の支出",
        "残り",
    ],
)
async def test_a_quick_word_after_a_quick_question_in_any_language_is_answered_by_code(
    databases: Databases, last_turn: str
) -> None:
    """The last turn may be the word typed, or the question a button, chip or WhatsApp word
    asks, in any of the three languages."""
    asker = Asker(await _person(databases), channel="web")

    _, follow_up = await _ask_all(databases, asker, last_turn, "per kategori")

    assert follow_up.model_calls == []


async def test_only_the_last_turn_decides_whether_a_quick_word_stands_alone(
    databases: Databases,
) -> None:
    asker = Asker(await _person(databases), channel="telegram")

    *_, this_month = await _ask_all(
        databases, asker, "berapa pengeluaran kopi?", "sisa", "bulan ini"
    )

    assert this_month.model_calls == []


@pytest.mark.parametrize("text", ["bulan ini makan", "sisa uang", "per kategori makan?", "?"])
def test_only_the_whole_message_is_a_quick_word(text: str) -> None:
    assert quick_word_of(text) is None
