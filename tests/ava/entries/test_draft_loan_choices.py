"""What the person may choose about the loan on a draft (D162): how much it goes down, or only
the spending. Nothing touches the loan before the confirm."""

import pytest

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.holding_fixtures import add_loan
from ...support.loan_drafts import (
    TYPED_ON,
    change_draft,
    confirm,
    draft_from,
    owed,
    person_owing,
)


async def test_the_loan_goes_down_by_the_amount_the_person_chose(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        changed = await change_draft(client, me, draft["draft_id"], loan_amount_minor=800_000)
        owed_while_waiting = await owed(databases, me)
        saved = await confirm(client, me, draft["draft_id"])
    offered = changed.get("loan")
    assert offered is not None
    assert (offered["lowered_by_minor"], offered["after_minor"]) == (800_000, 14_200_000)
    assert changed["amount_minor"] == 1_200_000  # the spending keeps its full amount
    assert owed_while_waiting == 15_000_000
    assert saved["amount_minor"] == 1_200_000
    assert saved.get("loan") == {"name": "motor", "left_minor": 14_200_000}


async def test_a_loan_goes_down_by_the_full_payment_at_first(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        changed = await change_draft(client, me, draft["draft_id"], amount_minor=1_300_000)
    before, after = draft.get("loan"), changed.get("loan")
    assert before is not None and before["lowered_by_minor"] == 1_200_000
    assert after is not None and after["lowered_by_minor"] == 1_300_000


async def test_a_chosen_amount_stays_when_the_spending_changes(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        await change_draft(client, me, draft["draft_id"], loan_amount_minor=800_000)
        changed = await change_draft(client, me, draft["draft_id"], amount_minor=1_300_000)
    offered = changed.get("loan")
    assert offered is not None and offered["lowered_by_minor"] == 800_000


async def test_a_chosen_amount_is_dropped_for_another_loan(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with databases.owner.begin() as connection:
        other = str(await add_loan(connection, me, 3_000_000, TYPED_ON, name="hp"))
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        await change_draft(client, me, draft["draft_id"], loan_amount_minor=800_000)
        renamed = await change_draft(client, me, draft["draft_id"], transaction_name="cicilan hp")
    offered = renamed.get("loan")
    assert offered is not None
    assert (offered["holding_id"], offered["lowered_by_minor"]) == (other, 1_200_000)


async def test_only_the_spending_is_saved_when_the_person_says_so(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        changed = await change_draft(client, me, draft["draft_id"], leaves_loan_alone=True)
        saved = await confirm(client, me, draft["draft_id"])
    assert changed.get("loan") is None
    assert saved["status"] == "saved"
    # The person chose this, so the save doesn't report a loan that went missing.
    assert "loan" not in saved
    assert "is_loan_left_alone" not in saved
    assert await owed(databases, me) == 15_000_000


async def test_a_loan_left_alone_can_be_lowered_again(databases: Databases) -> None:
    me, loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        await change_draft(client, me, draft["draft_id"], leaves_loan_alone=True)
        changed = await change_draft(client, me, draft["draft_id"], leaves_loan_alone=False)
    offered = changed.get("loan")
    assert offered is not None and offered["holding_id"] == loan


async def test_a_loan_left_alone_stays_so_when_the_name_is_fixed(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        await change_draft(client, me, draft["draft_id"], leaves_loan_alone=True)
        renamed = await change_draft(
            client, me, draft["draft_id"], transaction_name="cicilan motor beat"
        )
    assert renamed.get("loan") is None


@pytest.mark.parametrize("amount", [0, -1, 10**15])
async def test_an_amount_no_entry_could_have_is_refused(databases: Databases, amount: int) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, "cicilan motor 1,2jt")
        answer = await client.patch(
            f"/v1/entries/drafts/{draft['draft_id']}",
            json={"user_id": str(me), "loan_amount_minor": amount},
            headers=headers(),
        )
    assert answer.status_code == 422
