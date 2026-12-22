"""Drafts in the owner's home currency (D39): rupiah or yen, kept apart, business ledgers rupiah."""

import uuid

import httpx
from sqlalchemy import update

from ava.content.tables import users
from ava.entries.search import EntryQuery, find_entries
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.parsing.amount import MAX_ENTRY_YEN, Currency
from tests.conftest import Databases
from tests.support.ava_client import add_person, attach_form, ava_client, headers, jpeg
from tests.support.entry_json import EntryDraftJson


async def _draft(
    client: httpx.AsyncClient,
    user_id: uuid.UUID,
    text: str,
    business_id: uuid.UUID | None = None,
) -> EntryDraftJson:
    body = {"user_id": str(user_id), "text": text}
    if business_id is not None:
        body["business_id"] = str(business_id)
    response = await client.post("/v1/entries/drafts", json=body, headers=headers())
    return response.json()


async def _confirm(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str, **corrections: object
) -> dict[str, object]:
    body = {"user_id": str(user_id), **corrections}
    response = await client.post(
        f"/v1/entries/drafts/{draft_id}/confirm", json=body, headers=headers()
    )
    return response.json()


async def _set_home(databases: Databases, user_id: uuid.UUID, home: Currency) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(home_currency=home)
        )


async def _person_at_home_in(databases: Databases, home: Currency) -> uuid.UUID:
    user_id = await add_person(databases.app)
    await _set_home(databases, user_id, home)
    return user_id


async def _drafted(databases: Databases, home: Currency, text: str) -> EntryDraftJson:
    user_id = await _person_at_home_in(databases, home)
    async with ava_client(databases.app) as client:
        return await _draft(client, user_id, text)


async def test_everyone_starts_with_a_rupiah_home(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "makan 25000")
    assert (draft["amount_minor"], draft["currency"]) == (25_000, "IDR")


async def test_a_yen_home_drafts_plain_digits_in_yen(databases: Databases) -> None:
    draft = await _drafted(databases, Currency.JPY, "makan 1200")
    assert (draft["status"], draft["amount_minor"], draft["currency"]) == ("draft", 1_200, "JPY")


async def test_a_yen_mark_drafts_yen_for_a_rupiah_home(databases: Databases) -> None:
    draft = await _drafted(databases, Currency.IDR, "ramen ¥1200")
    assert (draft["amount_minor"], draft["currency"]) == (1_200, "JPY")


async def test_implied_rupiah_is_drafted_as_rupiah_to_confirm_for_a_yen_home(
    databases: Databases,
) -> None:
    draft = await _drafted(databases, Currency.JPY, "makan 25rb")
    assert (draft["amount_minor"], draft["currency"], draft.get("confirm_currency")) == (
        25_000,
        "IDR",
        True,
    )


async def test_implied_rupiah_needs_no_confirming_for_a_rupiah_home(databases: Databases) -> None:
    draft = await _drafted(databases, Currency.IDR, "makan 25rb")
    assert draft.get("confirm_currency") is False


async def test_a_marked_amount_needs_no_confirming(databases: Databases) -> None:
    draft = await _drafted(databases, Currency.JPY, "makan Rp25.000")
    assert draft.get("confirm_currency") is False


async def test_a_small_bare_number_is_a_yen_draft_to_confirm_for_a_yen_home(
    databases: Databases,
) -> None:
    draft = await _drafted(databases, Currency.JPY, "kopi 500")
    assert (draft["status"], draft["amount_minor"], draft["currency"]) == ("draft", 500, "JPY")


async def test_plain_digits_over_the_yen_limit_are_refused_for_a_yen_home(
    databases: Databases,
) -> None:
    draft = await _drafted(databases, Currency.JPY, f"bayar {MAX_ENTRY_YEN + 1}")
    assert (draft["status"], draft.get("why")) == ("unreadable", "over_limit")


async def test_yen_and_rupiah_entries_are_totalled_apart(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        for text in ("ramen ¥1200", "kopi 35rb"):
            await _confirm(client, user_id, (await _draft(client, user_id, text))["draft_id"])
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with databases.owner.connect() as connection:
        found = await find_entries(connection, owner, EntryQuery())
    assert found.totals == {"spending": {"IDR": 35_000, "JPY": 1_200}}


async def test_a_yen_draft_corrected_over_the_yen_limit_is_not_saved(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "ramen ¥1200")
        saved = await _confirm(client, user_id, draft["draft_id"], amount_minor=MAX_ENTRY_YEN + 1)
    assert saved["status"] == "amount_out_of_range"


async def test_a_business_ledger_refuses_yen_as_a_foreign_currency(databases: Databases) -> None:
    business_id = uuid.uuid4()
    user_id = await add_person(databases.app, business_id=business_id)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "ramen ¥1200", business_id=business_id)
    assert (draft["status"], draft.get("why")) == ("unreadable", "foreign_currency")


async def test_a_business_ledger_reads_plain_digits_as_rupiah_whatever_the_home(
    databases: Databases,
) -> None:
    business_id = uuid.uuid4()
    member = await add_person(databases.app, business_id=business_id)
    await _set_home(databases, member, Currency.JPY)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, member, "makan 25000", business_id=business_id)
    assert (draft["amount_minor"], draft["currency"]) == (25_000, "IDR")


async def _attach(databases: Databases, form: dict[str, str]) -> dict[str, object]:
    async with ava_client(databases.app) as client:
        response = await client.post(
            "/v1/attachments",
            data=form,
            files={"file": ("receipt.jpg", jpeg(), "image/jpeg")},
            headers=headers(),
        )
    return response.json()


async def test_g2_accepts_a_yen_entry_in_a_persons_own_ledger(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    attached = await _attach(databases, attach_form(user_id, currency="JPY"))
    assert "reason" not in attached


async def test_g2_refuses_a_yen_entry_in_a_business_ledger(databases: Databases) -> None:
    business_id = uuid.uuid4()
    user_id = await add_person(databases.app, business_id=business_id)
    form = attach_form(user_id, currency="JPY", business_id=business_id)
    attached = await _attach(databases, form)
    assert attached["reason"] == "missing_transaction_fields"


async def _form_draft(
    databases: Databases, user_id: uuid.UUID, business_id: uuid.UUID | None = None
) -> dict[str, object]:
    form: dict[str, object] = {
        "user_id": str(user_id),
        "transaction_name": "Sewa",
        "amount_minor": 50_000,
        "direction": "spending",
        "occurred_on": "2026-11-20",
    }
    if business_id is not None:
        form["business_id"] = str(business_id)
    async with ava_client(databases.app) as client:
        response = await client.post("/v1/entries/drafts/form", json=form, headers=headers())
    return response.json()


async def test_a_form_entry_takes_a_yen_home(databases: Databases) -> None:
    user_id = await _person_at_home_in(databases, Currency.JPY)
    assert (await _form_draft(databases, user_id))["currency"] == "JPY"


async def test_a_form_entry_in_a_business_ledger_is_rupiah_whatever_the_home(
    databases: Databases,
) -> None:
    business_id = uuid.uuid4()
    member = await add_person(databases.app, business_id=business_id)
    await _set_home(databases, member, Currency.JPY)
    assert (await _form_draft(databases, member, business_id))["currency"] == "IDR"


async def _form_in(
    databases: Databases, currency: str, amount: int, business_id: uuid.UUID | None = None
) -> httpx.Response:
    user_id = await add_person(databases.app, business_id=business_id)
    form: dict[str, object] = {
        "user_id": str(user_id),
        "transaction_name": "Ramen",
        "amount_minor": amount,
        "occurred_on": "2026-11-20",
        "currency": currency,
    }
    if business_id is not None:
        form["business_id"] = str(business_id)
    async with ava_client(databases.app) as client:
        return await client.post("/v1/entries/drafts/form", json=form, headers=headers())


async def test_a_form_entry_names_its_currency_over_the_home(databases: Databases) -> None:
    response = await _form_in(databases, "JPY", 1_200)
    assert response.json()["currency"] == "JPY"


async def test_a_form_entry_over_the_yen_limit_is_refused(databases: Databases) -> None:
    response = await _form_in(databases, "JPY", MAX_ENTRY_YEN + 1)
    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY


async def test_a_yen_form_entry_in_a_business_is_refused(databases: Databases) -> None:
    response = await _form_in(databases, "JPY", 1_200, business_id=uuid.uuid4())
    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY


async def test_a_saved_yen_entry_cannot_be_changed_past_the_yen_limit(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "ramen ¥1200")
        saved = await _confirm(client, user_id, draft["draft_id"])
        changed = await client.patch(
            f"/v1/entries/{saved['entry_id']}",
            json={"user_id": str(user_id), "amount_minor": MAX_ENTRY_YEN + 1},
            headers=headers(),
        )
    assert changed.status_code == httpx.codes.UNPROCESSABLE_ENTITY
