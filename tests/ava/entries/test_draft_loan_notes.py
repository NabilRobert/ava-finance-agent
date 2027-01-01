"""Why a payment leaves its loan as it is (D162), said on the draft: the loan's amount was typed
after the payment, or the payment is in another currency."""

from datetime import timedelta

from ...conftest import Databases
from ...support.ava_client import ava_client
from ...support.holding_fixtures import add_loan
from ...support.loan_drafts import (
    TYPED_ON,
    change_draft,
    confirm,
    draft_from,
    owed,
    person_owing,
)

BEFORE_TYPED = (TYPED_ON - timedelta(days=1)).isoformat()


async def test_a_payment_older_than_the_typed_amount_says_why_it_stays(
    databases: Databases,
) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        older = await change_draft(client, me, draft["draft_id"], occurred_on=BEFORE_TYPED)
    now, then = draft.get("loan"), older.get("loan")
    assert now is not None and now["typed_later_on"] is None
    assert then is not None and then["typed_later_on"] == TYPED_ON.isoformat()
    assert then["after_minor"] == then["before_minor"]


async def test_a_payment_on_the_day_the_amount_was_typed_still_counts(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        same_day = await change_draft(
            client, me, draft["draft_id"], occurred_on=TYPED_ON.isoformat()
        )
    shown = same_day.get("loan")
    assert shown is not None
    assert (shown["typed_later_on"], shown["after_minor"]) == (None, 13_800_000)


async def test_a_payment_in_another_currency_says_why_the_loan_stays(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 5000 yen")
        saved = await confirm(client, me, draft["draft_id"])
    assert draft.get("loan") is None
    assert draft.get("loan_in_other_currency") == {"name": "motor", "currency": "IDR"}
    assert saved["status"] == "saved"
    assert "is_loan_left_alone" not in saved  # the draft already said so
    assert await owed(databases, me) == 15_000_000


async def test_no_loan_is_named_when_several_are_in_another_currency(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with databases.owner.begin() as connection:
        await add_loan(connection, me, 2_000_000, TYPED_ON)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 5000 yen")
        saved = await confirm(client, me, draft["draft_id"])
    assert draft.get("loan_in_other_currency") is None
    assert draft.get("loan_choices") is None
    assert saved["status"] == "saved"
