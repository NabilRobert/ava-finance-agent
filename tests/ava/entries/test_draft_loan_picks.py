"""A payment that fits several of the person's loans (D162): the draft asks which one, and the
✅ waits for the answer."""

import uuid

from sqlalchemy import update

from ava.content.asset_tables import holdings

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.entry_json import LoanChoiceJson
from ...support.holding_fixtures import add_loan
from ...support.loan_drafts import (
    PAID_ON,
    TYPED_ON,
    change_draft,
    confirm,
    draft_from,
    owed,
    person_owing,
)

PAYMENT = "cicilan motor 1,2jt"


async def _owing_twice(databases: Databases) -> tuple[uuid.UUID, str, str]:
    """Someone with the loans "motor beat" (15 juta) and "motor vario" (2 juta), and their ids."""
    me, beat = await person_owing(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(update(holdings).values(name="motor beat"))
        vario = str(await add_loan(connection, me, 2_000_000, TYPED_ON, name="motor vario"))
    return me, beat, vario


async def test_a_payment_that_fits_two_loans_offers_both(databases: Databases) -> None:
    me, beat, vario = await _owing_twice(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
    expected: list[LoanChoiceJson] = [
        {"holding_id": beat, "name": "motor beat", "left_minor": 15_000_000},
        {"holding_id": vario, "name": "motor vario", "left_minor": 2_000_000},
    ]
    offered = draft.get("loan_choices") or []
    assert sorted(offered, key=lambda loan: loan["name"]) == expected
    assert draft.get("loan") is None


async def test_the_loan_the_person_picks_goes_down(databases: Databases) -> None:
    me, _beat, vario = await _owing_twice(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        picked = await change_draft(client, me, draft["draft_id"], loan_id=vario)
        saved = await confirm(client, me, draft["draft_id"])
    shown = picked.get("loan")
    assert shown is not None
    assert (shown["holding_id"], shown["after_minor"]) == (vario, 800_000)
    assert picked.get("loan_choices") is None
    assert saved.get("loan") == {"name": "motor vario", "left_minor": 800_000}
    assert await owed(databases, me) == 15_800_000


async def test_a_draft_is_not_saved_before_a_loan_is_picked(databases: Databases) -> None:
    me, _beat, vario = await _owing_twice(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        refused = await confirm(client, me, draft["draft_id"])
        await change_draft(client, me, draft["draft_id"], loan_id=vario)
        saved = await confirm(client, me, draft["draft_id"])  # the draft was still there
    assert refused["status"] == "choose_loan"
    assert saved["status"] == "saved"


async def test_picking_neither_saves_only_the_spending(databases: Databases) -> None:
    me, _beat, _vario = await _owing_twice(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        neither = await change_draft(client, me, draft["draft_id"], leaves_loan_alone=True)
        saved = await confirm(client, me, draft["draft_id"])
    assert neither.get("loan_choices") is None
    assert saved["status"] == "saved"
    assert await owed(databases, me) == 17_000_000


async def test_a_loan_picked_after_neither_goes_down(databases: Databases) -> None:
    me, beat, _vario = await _owing_twice(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        await change_draft(client, me, draft["draft_id"], leaves_loan_alone=True)
        picked = await change_draft(client, me, draft["draft_id"], loan_id=beat)
    shown = picked.get("loan")
    assert shown is not None and shown["holding_id"] == beat


async def test_an_amount_chosen_for_one_loan_is_dropped_for_the_other(databases: Databases) -> None:
    me, beat, vario = await _owing_twice(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        await change_draft(client, me, draft["draft_id"], loan_id=beat, loan_amount_minor=800_000)
        picked = await change_draft(client, me, draft["draft_id"], loan_id=vario)
    shown = picked.get("loan")
    assert shown is not None and shown["lowered_by_minor"] == 1_200_000


async def test_a_new_name_forgets_the_picked_loan(databases: Databases) -> None:
    me, beat, vario = await _owing_twice(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        await change_draft(client, me, draft["draft_id"], loan_id=beat)
        renamed = await change_draft(
            client, me, draft["draft_id"], transaction_name="cicilan motor vario"
        )
    shown = renamed.get("loan")
    assert shown is not None and shown["holding_id"] == vario


async def test_a_loan_the_draft_never_offered_is_refused(databases: Databases) -> None:
    me, _beat, _vario = await _owing_twice(databases)
    async with databases.owner.begin() as connection:
        phone = str(await add_loan(connection, me, 3_000_000, TYPED_ON, name="hp"))
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        answer = await client.patch(
            f"/v1/entries/drafts/{draft['draft_id']}",
            json={"user_id": str(me), "loan_id": phone},
            headers=headers(),
        )
    assert (answer.status_code, answer.json()["status"]) == (422, "unknown_loan")


async def _close(databases: Databases, *loans: str) -> None:
    async with databases.owner.begin() as connection:
        for loan in loans:
            this_loan = holdings.c.holding_id == uuid.UUID(loan)
            await connection.execute(update(holdings).where(this_loan).values(closed_on=PAID_ON))


async def test_the_last_open_loan_is_still_asked_about(databases: Databases) -> None:
    """The payment may have been the closed loan's last one, so the other isn't assumed."""
    me, beat, vario = await _owing_twice(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        await _close(databases, beat)
        shown = await change_draft(client, me, draft["draft_id"], category="Transport")
        refused = await confirm(client, me, draft["draft_id"])
    assert shown.get("loan") is None
    assert [loan["holding_id"] for loan in shown.get("loan_choices") or []] == [vario]
    assert refused["status"] == "choose_loan"


async def test_only_the_spending_is_saved_when_every_loan_closed(databases: Databases) -> None:
    me, beat, vario = await _owing_twice(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        await _close(databases, beat, vario)
        saved = await confirm(client, me, draft["draft_id"])
    assert saved["status"] == "saved"
    assert saved.get("is_loan_left_alone") is True


async def test_a_picked_loan_that_closed_never_lowers_the_other(databases: Databases) -> None:
    me, beat, _vario = await _owing_twice(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        await change_draft(client, me, draft["draft_id"], loan_id=beat)
        await _close(databases, beat)
        saved = await confirm(client, me, draft["draft_id"])
    assert saved.get("is_loan_left_alone") is True
    assert await owed(databases, me) == 2_000_000  # motor vario, as it was
