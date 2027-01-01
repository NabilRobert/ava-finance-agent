"""A loan follows a payment that is changed or deleted after it was saved (D162)."""

from datetime import timedelta

import pytest

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.loan_drafts import TYPED_ON, change_saved, owed, person_owing, saved_payment

OWED = 15_000_000  # as person_owing types it


async def test_the_loan_follows_a_changed_amount(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        await change_saved(client, me, entry_id, amount_minor=1_500_000)
    assert await owed(databases, me) == OWED - 1_500_000


async def test_changing_one_payment_leaves_the_others_alone(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        first = await saved_payment(client, me)
        await saved_payment(client, me)
        await change_saved(client, me, first, amount_minor=1_500_000)
    assert await owed(databases, me) == OWED - 1_500_000 - 1_200_000


async def test_an_amount_chosen_for_the_loan_stays_when_the_spending_changes(
    databases: Databases,
) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me, loan_amount_minor=1_000_000)
        await change_saved(client, me, entry_id, amount_minor=1_500_000)
    assert await owed(databases, me) == OWED - 1_000_000


async def test_a_chosen_amount_stays_even_after_the_spending_once_equalled_it(
    databases: Databases,
) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me, loan_amount_minor=1_000_000)
        await change_saved(client, me, entry_id, amount_minor=1_000_000)
        await change_saved(client, me, entry_id, amount_minor=1_500_000)
    assert await owed(databases, me) == OWED - 1_000_000


@pytest.mark.parametrize(
    ("days_from_typed", "left"),
    [(-1, OWED), (1, OWED - 1_200_000)],
    ids=["before-the-typed-amount", "after-the-typed-amount"],
)
async def test_the_payment_moves_with_the_entrys_day(
    databases: Databases, days_from_typed: int, left: int
) -> None:
    me, _loan = await person_owing(databases)
    moved_to = TYPED_ON + timedelta(days=days_from_typed)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        await change_saved(client, me, entry_id, occurred_on=moved_to.isoformat())
    assert await owed(databases, me) == left


async def test_money_in_is_no_longer_a_payment(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        await change_saved(client, me, entry_id, direction="income")
    assert await owed(databases, me) == OWED


@pytest.mark.parametrize(
    ("new_name", "left"),
    [
        ("bensin", OWED),
        ("cicilan hp", OWED),
        ("cicilan motor januari", OWED - 1_200_000),
    ],
    ids=["not-a-payment", "another-loans-payment", "still-this-loans-payment"],
)
async def test_a_new_name_keeps_the_payment_only_if_it_still_fits_the_loan(
    databases: Databases, new_name: str, left: int
) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        await change_saved(client, me, entry_id, transaction_name=new_name)
    assert await owed(databases, me) == left


@pytest.mark.parametrize(
    ("mistake", "put_right"),
    [
        ({"transaction_name": "bensin"}, {"transaction_name": "cicilan motor"}),
        ({"direction": "income"}, {"direction": "spending"}),
    ],
    ids=["renamed", "turned-into-money-in"],
)
async def test_a_mistake_put_right_lowers_the_loan_again(
    databases: Databases, mistake: dict[str, str], put_right: dict[str, str]
) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        await change_saved(client, me, entry_id, **mistake)
        await change_saved(client, me, entry_id, amount_minor=1_500_000)
        between = await owed(databases, me)
        await change_saved(client, me, entry_id, **put_right)
    assert (between, await owed(databases, me)) == (OWED, OWED - 1_500_000)


async def test_spending_kept_apart_from_the_loan_never_becomes_a_payment_by_a_rename(
    databases: Databases,
) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me, leaves_loan_alone=True)
        await change_saved(client, me, entry_id, transaction_name="cicilan motor januari")
    assert await owed(databases, me) == OWED


async def test_renaming_the_loan_keeps_its_payments_when_one_is_changed(
    databases: Databases,
) -> None:
    me, loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        path = f"/v1/people/{me}/holdings/{loan}"
        renamed = await client.patch(path, json={"name": "vario"}, headers=headers())
        assert renamed.status_code == 200
        await change_saved(client, me, entry_id, amount_minor=1_500_000)
    assert await owed(databases, me) == OWED - 1_500_000


async def test_a_new_category_leaves_the_loan_as_it_was(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        await change_saved(client, me, entry_id, category="Transport")
    assert await owed(databases, me) == OWED - 1_200_000


async def test_deleting_the_payment_raises_the_loan_again(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        entry_id = await saved_payment(client, me)
        lowered = await owed(databases, me)
        who = {"user_id": str(me)}
        await client.delete(f"/v1/entries/{entry_id}", params=who, headers=headers())
    assert (lowered, await owed(databases, me)) == (OWED - 1_200_000, OWED)
