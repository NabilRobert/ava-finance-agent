"""A draft that pays one of the person's loans (D162): it shows what the loan goes down to, and
one ✅ saves the spending and the payment together."""

from datetime import date, timedelta

import pytest
from sqlalchemy import delete, update

from ava.content.asset_tables import holdings

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.entry_json import EntryDraftJson
from ...support.holding_fixtures import NOW, add_loan, switch_assets
from ...support.loan_drafts import (
    PAID_ON,
    TYPED_ON,
    change_draft,
    confirm,
    draft_from,
    owed,
    person_owing,
)


async def test_a_payment_shows_what_its_loan_goes_down_to(databases: Databases) -> None:
    me, loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
    assert draft.get("loan") == {
        "holding_id": loan,
        "name": "motor",
        "before_minor": 15_000_000,
        "lowered_by_minor": 1_200_000,
        "after_minor": 13_800_000,
        "typed_later_on": None,
    }


async def test_one_confirm_saves_the_spending_and_lowers_the_loan(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        owed_before = await owed(databases, me)
        saved = await confirm(client, me, draft["draft_id"])
    assert owed_before == 15_000_000  # a draft alone lowers nothing
    assert (saved["status"], saved["amount_minor"]) == ("saved", 1_200_000)
    assert saved.get("loan") == {"name": "motor", "left_minor": 13_800_000}
    assert await owed(databases, me) == 13_800_000


async def test_a_payment_over_what_is_left_stops_at_zero(databases: Databases) -> None:
    me, _loan = await person_owing(databases, rupiah=1_000_000)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        saved = await confirm(client, me, draft["draft_id"])
    loan = draft.get("loan")
    assert loan is not None
    assert (loan["before_minor"], loan["after_minor"]) == (1_000_000, 0)
    assert saved["amount_minor"] == 1_200_000  # the spending keeps its full amount
    assert saved.get("loan") == {"name": "motor", "left_minor": 0}


async def test_a_payment_dated_before_the_typed_amount_shows_no_change(
    databases: Databases,
) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        earlier = (TYPED_ON - timedelta(days=3)).isoformat()
        changed = await change_draft(client, me, draft["draft_id"], occurred_on=earlier)
        saved = await confirm(client, me, draft["draft_id"])
    loan = changed.get("loan")
    assert loan is not None
    assert (loan["before_minor"], loan["after_minor"]) == (15_000_000, 15_000_000)
    assert saved.get("loan") == {"name": "motor", "left_minor": 15_000_000}


async def test_changing_the_amount_changes_what_the_loan_goes_down_to(
    databases: Databases,
) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        changed = await change_draft(client, me, draft["draft_id"], amount_minor=1_000_000)
        await confirm(client, me, draft["draft_id"])
    loan = changed.get("loan")
    assert loan is not None and loan["after_minor"] == 14_000_000
    assert await owed(databases, me) == 14_000_000


@pytest.mark.parametrize("change", [{"transaction_name": "bensin"}, {"direction": "income"}])
async def test_a_draft_changed_to_something_else_leaves_the_loan_alone(
    databases: Databases, change: dict[str, str]
) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        changed = await change_draft(client, me, draft["draft_id"], **change)
        saved = await confirm(client, me, draft["draft_id"])
    assert changed.get("loan") is None
    assert "loan" not in saved
    assert await owed(databases, me) == 15_000_000


@pytest.mark.parametrize("name", ["bensin", "cicilan hp"])  # no payment, and another loan's
async def test_a_name_sent_with_the_confirm_leaves_the_loan_alone(
    databases: Databases, name: str
) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        saved = await confirm(client, me, draft["draft_id"], transaction_name=name)
    assert saved["status"] == "saved"
    assert "loan" not in saved
    assert await owed(databases, me) == 15_000_000


async def test_a_loan_added_while_the_draft_waits_is_left_alone(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await switch_assets(connection, me, is_on=True)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        async with databases.owner.begin() as connection:
            await add_loan(connection, me, 13_800_000, TYPED_ON)  # this payment already off
        await confirm(client, me, draft["draft_id"])
    assert "loan" not in draft
    assert await owed(databases, me) == 13_800_000


async def test_a_payment_in_another_currency_is_only_spending(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 5000 yen")
    assert draft["currency"] == "JPY"
    assert "loan" not in draft


async def test_with_assets_off_a_payment_is_only_spending(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with databases.owner.begin() as connection:
        await switch_assets(connection, me, is_on=False, at=NOW + timedelta(days=1))
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
    assert "loan" not in draft


@pytest.mark.parametrize("gone", ["closed", "deleted", "assets off"])
async def test_a_loan_gone_before_the_confirm_still_saves_the_spending(
    databases: Databases, gone: str
) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        async with databases.owner.begin() as connection:
            if gone == "closed":
                await connection.execute(update(holdings).values(closed_on=date.today()))
            elif gone == "deleted":
                await connection.execute(delete(holdings))
            else:
                await switch_assets(connection, me, is_on=False, at=NOW + timedelta(days=1))
        saved = await confirm(client, me, draft["draft_id"])
    assert saved["status"] == "saved"
    assert "loan" not in saved
    assert saved.get("is_loan_left_alone") is True  # so the chat can say it wasn't lowered


@pytest.mark.parametrize("text", ["utang motor 500rb", "kpr motor 500rb", "pinjaman motor 500rb"])
async def test_a_new_debt_is_never_taken_as_a_payment(databases: Databases, text: str) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, text)
        changed = await change_draft(client, me, draft["draft_id"], amount_minor=600_000)
        await confirm(client, me, draft["draft_id"])
    assert "loan" not in draft
    assert changed.get("loan") is None
    assert await owed(databases, me) == 15_000_000


@pytest.mark.parametrize("text", ["bayar kpr motor 500rb", "lunasin pinjaman motor 500rb"])
async def test_a_debt_word_with_a_pay_word_is_a_payment(databases: Databases, text: str) -> None:
    me, loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, text)
    offered = draft.get("loan")
    assert offered is not None and offered["holding_id"] == loan


async def test_a_loan_shows_once_the_amount_is_chosen(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "bayar utang motor 500rb")  # "utang": Yosan asks first
        chosen = await change_draft(client, me, draft["draft_id"], amount_minor=500_000)
    offered = chosen.get("loan")
    assert (draft["status"], draft.get("loan")) == ("choose_amount", None)
    assert offered is not None and offered["after_minor"] == 14_500_000


async def test_a_payment_typed_in_the_form_shows_its_loan(databases: Databases) -> None:
    me, loan = await person_owing(databases)
    form = {
        "user_id": str(me),
        "transaction_name": "Cicilan motor",
        "amount_minor": 1_200_000,
        "direction": "spending",
        "occurred_on": PAID_ON.isoformat(),
    }
    async with ava_client(databases.app) as client:
        answer = await client.post("/v1/entries/drafts/form", json=form, headers=headers())
    draft: EntryDraftJson = answer.json()
    offered = draft.get("loan")
    assert offered is not None and offered["holding_id"] == loan


async def test_an_amount_named_afterwards_shows_its_loan(databases: Databases) -> None:
    me, loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        await draft_from(client, me, "1,2jt")
        named = await draft_from(client, me, "cicilan motor")
    offered = named.get("loan")
    assert offered is not None and offered["holding_id"] == loan


async def test_a_draft_flipped_to_income_and_back_pays_its_loan_again(databases: Databases) -> None:
    me, loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        income = await change_draft(client, me, draft["draft_id"], direction="income")
        spending = await change_draft(client, me, draft["draft_id"], direction="spending")
    offered = spending.get("loan")
    assert income.get("loan") is None
    assert offered is not None and offered["holding_id"] == loan


async def test_renaming_a_draft_to_a_payment_shows_its_loan(databases: Databases) -> None:
    me, loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "transfer 1,2jt")
        renamed = await change_draft(
            client, me, draft["draft_id"], transaction_name="cicilan motor"
        )
    offered = renamed.get("loan")
    assert offered is not None and offered["holding_id"] == loan
