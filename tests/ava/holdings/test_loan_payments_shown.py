"""The same loan amount everywhere it is shown (D162): the card that updates a loan, the export's
history and the Google Sheet. The Assets page and Ask read `worth_on` (test_loan_payments.py)."""

import csv
import io
import uuid
import zipfile
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, func, select

from ava.content.sheet_tables import sheet_updates
from ava.notices.assets import NOTICE_VERSION

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.holding_fixtures import add_loan, pay_loan, switch_assets
from ...support.sheet_fakes import FakeSheets
from ...support.sheet_people import connect_person

TYPED_ON = date(2026, 12, 1)
PAID_ON = date(2027, 1, 1)


async def test_the_card_that_updates_a_loan_shows_what_is_left_of_it(databases: Databases) -> None:
    switch_on = {"is_on": True, "notice_version": NOTICE_VERSION, "channel": "web"}
    async with ava_client(databases.app) as client:
        user_id = await add_person(databases.app)
        person = {"user_id": str(user_id)}
        await client.post(f"/v1/people/{user_id}/assets", json=switch_on, headers=headers())

        async def draft(text: str) -> dict[str, str]:
            sent = {**person, "text": text}
            return (await client.post("/v1/holdings/drafts", json=sent, headers=headers())).json()

        first = await draft("utang motor 15jt")
        confirm = f"/v1/holdings/drafts/{first['draft_id']}/confirm"
        saved = (await client.post(confirm, params=person, headers=headers())).json()
        async with databases.owner.begin() as connection:
            loan, day = uuid.UUID(saved["holding_id"]), date.fromisoformat(first["on_day"])
            later = datetime.now(UTC) + timedelta(hours=1)
            await pay_loan(connection, user_id, loan, 1_200_000, day, later)
        second = await draft("utang motor 13jt")
    assert second["previous_amount_minor"] == 13_800_000  # not the 15,000,000 typed


async def test_the_export_s_history_has_a_row_for_the_day_of_each_payment(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        loan = await add_loan(connection, user_id, 15_000_000, TYPED_ON)
        await pay_loan(connection, user_id, loan, 1_200_000, PAID_ON)
    async with ava_client(databases.app) as client:
        answer = await client.get(
            "/v1/exports", params={"user_id": str(user_id)}, headers=headers()
        )
    with zipfile.ZipFile(io.BytesIO(answer.content)) as archive:
        history = csv.DictReader(io.StringIO(archive.read("aset-riwayat.csv").decode()))
        rows = [(row["on_day"], row["amount"]) for row in history]
    assert rows == [("2026-12-01", "15000000"), ("2027-01-01", "13800000")]


async def test_a_payment_makes_the_google_sheet_due(databases: Databases) -> None:
    person = await connect_person(databases.owner, FakeSheets())
    async with databases.owner.begin() as connection:
        await switch_assets(connection, person.user_id, is_on=True)
        loan = await add_loan(connection, person.user_id, 15_000_000, TYPED_ON)
        await connection.execute(delete(sheet_updates))
        await pay_loan(connection, person.user_id, loan, 1_200_000, PAID_ON)
        due = await connection.scalar(select(func.count()).select_from(sheet_updates))
    assert due == 1
