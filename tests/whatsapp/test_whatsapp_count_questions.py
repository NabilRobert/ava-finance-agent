"""On WhatsApp, "3 pengeluaran terbesar ..." gets D125's biggest-3 answer, written by code,
where it used to ask which amount was meant, Rp3 or Rp3.000 (bug hunt 158). December 2025
is used so the period is whole whatever today is."""

import uuid
from datetime import date

from ava.ask.plain_lines import LINES
from ava.content.tables import ledger_entries
from ava.metadata.vocabulary import EntryDirection

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk
from .test_whatsapp_ratings import CountedModel

DECEMBER_2025 = (("Listrik", 461_000), ("Makan siang", 46_000), ("Kopi", 31_000), ("Teh", 9_000))


async def _note_december(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        for day, (name, amount) in enumerate(DECEMBER_2025, start=1):
            await connection.execute(
                ledger_entries.insert().values(
                    entry_id=uuid.uuid4(),
                    user_id=user_id,
                    transaction_name=name,
                    amount_minor=amount,
                    currency="IDR",
                    occurred_on=date(2025, 12, day),
                    direction=EntryDirection.SPENDING,
                    category="Lainnya",
                )
            )


async def test_a_count_question_gets_the_biggest_three_with_no_model(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app)
    await _note_december(databases, user_id)
    counted = CountedModel()
    async with talk(databases.app, counted.model()) as chat:
        replies = await chat.say(lid, "3 pengeluaran terbesar desember 2025")
    heading = LINES["id"].biggest_many.partition("{period}")[0].format(count=3)
    answer = "\n".join(replies)
    assert answer.startswith(heading)
    assert all(name in answer for name, _ in DECEMBER_2025[:3])
    assert "Teh" not in answer  # the fourth biggest
    assert counted.calls == 0  # code wrote it
