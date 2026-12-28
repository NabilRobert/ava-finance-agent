"""A person's own payments (D132): what each one says, and that a proof opens only for the
person who sent it."""

import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TypedDict

import httpx
import pytest

from ava.entries.file_store import FileStore
from ava.payments import own_payments as own_payments_module
from ava.payments.own_payments import OwnPayment, own_payments
from ava.payments.proof_files import PROOF_RETENTION, purge_proofs
from ava.payments.requests import cancel
from ava.payments.setup import PaymentsSetup
from ava.payments.vocabulary import RequestState
from ava.people.freezing import freeze_person

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.payments import (
    FAKE_ACCOUNT,
    FAKE_NAME,
    FAKE_NUMBER,
    FAKE_PROVIDER,
    Payer,
    add_payer,
    approved,
    bring_to,
    decide,
    paying_ava,
    post_sign_up,
    send_code,
    send_proof,
    signed_up,
)

PDF, OTHER_PDF = b"%PDF-1.7 made up", b"%PDF-1.7 another"
NOON = datetime(2027, 3, 10, 5, tzinfo=UTC)  # in Jakarta


class Proof(TypedDict):
    proof_id: str
    media_type: str
    sent_at: str


class Payment(TypedDict):
    """The parts of an item the tests read."""

    request_id: str
    state: str
    standing: str | None
    proof_sent_at: str | None
    decided_at: str | None
    reject_reason: str | None
    returned_at: str | None
    first_day: str | None
    last_day: str | None
    code: str | None
    proofs: list[Proof]
    proofs_removed: bool


def _path(payer: Payer) -> str:
    return f"/v1/people/{payer.user_id}/plan-payments"


async def _list(client: httpx.AsyncClient, payer: Payer) -> list[Payment]:
    response = await client.get(_path(payer), headers=headers())
    assert response.status_code == 200
    return response.json()["items"]


async def _open(
    client: httpx.AsyncClient, payer: Payer, request_id: str, proof_id: str
) -> httpx.Response:
    path = f"{_path(payer)}/{request_id}/proofs/{proof_id}"
    return await client.get(path, headers=headers())


async def _sent(client: httpx.AsyncClient, payer: Payer, content: bytes = PDF) -> tuple[str, str]:
    """A sign-up of theirs with a proof: the request's id and the proof's."""
    await post_sign_up(client, payer)
    await send_proof(client, payer, content)
    [payment] = await _list(client, payer)
    return payment["request_id"], payment["proofs"][0]["proof_id"]


async def _at(databases: Databases, payer: Payer, now: datetime) -> list[OwnPayment]:
    async with databases.app.begin() as connection:
        return (await own_payments(connection, payer.user_id, None, now)).items


async def test_a_payment_that_is_on_says_when_it_was_paid_and_what_for(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request = await bring_to(client, payer, RequestState.ACTIVE, months=3)
        response = await client.get(_path(payer), headers=headers())
    [payment] = response.json()["items"]
    assert (payment["months"], payment["amount_minor"], payment["currency"]) == (3, 120_000, "IDR")
    assert (payment["state"], payment["standing"]) == ("active", "active")
    assert payment["plan"] == "pribadi"
    assert payment["last_day"] == request["active_until"]
    assert payment["created_at"] < payment["proof_sent_at"] < payment["decided_at"]
    assert payment["proofs"][0]["sent_at"] == payment["proof_sent_at"]
    assert (len(payment["code"]), payment["proofs_removed"]) == (5, False)
    assert response.json()["next"] is None


async def test_a_payment_approved_without_a_proof_says_none_was_sent(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        await decide(client, request_id, "approve")
        [payment] = await _list(client, payer)
    assert (payment["state"], payment["standing"]) == ("approved", None)
    assert (payment["proof_sent_at"], payment["proofs"]) == (None, [])
    assert payment["proofs_removed"] is False


async def test_a_payment_rejected_then_approved_keeps_its_first_proofs_time(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id, _ = await _sent(client, payer)
        await decide(client, request_id, "reject", {"reason": "Fotonya buram"})
        [rejected] = await _list(client, payer)
        await send_proof(client, payer, OTHER_PDF)
        [waiting] = await _list(client, payer)
        await decide(client, request_id, "approve")
        [done] = await _list(client, payer)
    assert (rejected["reject_reason"], rejected["decided_at"] is None) == ("Fotonya buram", False)
    assert (waiting["state"], waiting["decided_at"]) == ("proof_sent", None)
    assert (done["state"], done["reject_reason"], len(done["proofs"])) == ("approved", None, 2)
    assert done["proof_sent_at"] == rejected["proof_sent_at"] == done["proofs"][0]["sent_at"]


async def test_a_returned_and_undone_payment_shows_neither_days_nor_code(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request = await bring_to(client, payer, RequestState.UNDONE)
        await decide(client, str(request["request_id"]), "returned")
        [payment] = await _list(client, payer)
    assert (payment["state"], payment["standing"], payment["code"]) == ("undone", None, None)
    assert (payment["first_day"], payment["last_day"]) == (None, None)
    assert payment["returned_at"] is not None


async def test_a_sign_up_cancelled_with_nothing_sent_isnt_a_payment(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await bring_to(client, payer, RequestState.CANCELLED)
        assert await _list(client, payer) == []
        await _sent(client, payer)
        await client.delete(payer.path, headers=headers())
        [payment] = await _list(client, payer)
    assert (payment["state"], len(payment["proofs"])) == ("cancelled", 1)


async def test_a_payment_stays_and_says_its_proof_is_gone_after_a_year(
    databases: Databases, tmp_path: Path
) -> None:
    done, cancelled = await add_payer(databases), await add_payer(databases)
    async with paying_ava(databases, files_dir=tmp_path) as client:
        await bring_to(client, done, RequestState.ACTIVE)
        await _sent(client, cancelled)
        await client.delete(cancelled.path, headers=headers())
    later = datetime.now(UTC) + PROOF_RETENTION + timedelta(days=1)
    await purge_proofs(databases.owner, FileStore(tmp_path), later)
    for payer in (done, cancelled):
        [payment] = await _at(databases, payer, later)
        assert (payment.proofs, payment.is_proof_removed) == ([], True)
        assert payment.request.proof_sent_at is not None


async def test_the_standing_follows_the_persons_own_day(databases: Databases) -> None:
    payer = await add_payer(databases, zone="Europe/London")
    await approved(databases, payer, NOON)  # 13 March to 12 April
    at_night = datetime(2027, 4, 12, 20, tzinfo=UTC)  # still the 12th there, the 13th in Jakarta
    last_day, after = (
        await _at(databases, payer, at_night),
        await _at(databases, payer, at_night + timedelta(days=1)),
    )
    assert last_day[0].request.last_day == date(2027, 4, 12)
    assert (last_day[0].standing, after[0].standing) == ("active", "ended")


async def test_a_proof_opens_for_the_person_who_sent_it(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        opened = await _open(client, payer, *await _sent(client, payer))
    assert (opened.status_code, opened.content) == (200, PDF)
    assert opened.headers["cache-control"] == "private, no-store"
    assert opened.headers["x-content-type-options"] == "nosniff"
    assert opened.headers["content-disposition"].startswith("attachment;")


async def test_someone_elses_proof_is_not_there_by_either_id(databases: Databases) -> None:
    payer, other = await add_payer(databases), await add_payer(databases)
    async with paying_ava(databases) as client:
        own_request, own_proof = await _sent(client, payer)
        others_request, others_proof = await _sent(client, other)
        answers = [
            await _open(client, payer, others_request, others_proof),
            await _open(client, payer, own_request, others_proof),
            await _open(client, payer, others_request, own_proof),
            await _open(client, payer, own_request, str(uuid.uuid4())),
        ]
        listed = await _list(client, payer)
    assert [answer.status_code for answer in answers] == [404] * 4
    assert [payment["request_id"] for payment in listed] == [own_request]


@pytest.mark.parametrize(("is_damaged", "status"), [(False, 404), (True, 410)])
async def test_a_proof_whose_file_is_lost_or_damaged_says_so(
    databases: Databases, tmp_path: Path, is_damaged: bool, status: int
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases, files_dir=tmp_path) as client:
        ids = await _sent(client, payer)
        [file] = [path for path in tmp_path.rglob("*") if path.is_file()]
        if is_damaged:
            file.write_bytes(b"0" * file.stat().st_size)
        else:
            file.unlink()
        opened = await _open(client, payer, *ids)
    assert opened.status_code == status


async def test_a_frozen_person_can_look_at_their_payments(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        ids = await _sent(client, payer)
        async with databases.app.begin() as connection:
            assert await freeze_person(connection, payer.user_id, "asked", datetime.now(UTC))
        assert len(await _list(client, payer)) == 1
        assert (await _open(client, payer, *ids)).status_code == 200


@pytest.mark.parametrize("starts_on", [None, date(2999, 1, 1)])
async def test_neither_route_is_there_while_plans_are_off(
    databases: Databases, tmp_path: Path, starts_on: date | None
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases, files_dir=tmp_path) as client:
        ids = await _sent(client, payer)
    off = PaymentsSetup(starts_on, FAKE_ACCOUNT)
    async with paying_ava(databases, off, files_dir=tmp_path) as client:
        listed = await client.get(_path(payer), headers=headers())
        opened = await _open(client, payer, *ids)
    assert (listed.status_code, opened.status_code) == (404, 404)


async def test_no_payment_holds_the_bank_details(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await post_sign_up(client, payer)  # the state in which the Paket page does show them
        response = await client.get(_path(payer), headers=headers())
    assert len(response.json()["items"]) == 1
    assert response.headers["cache-control"] == "private, no-store"
    for detail in (FAKE_NUMBER, FAKE_NAME, FAKE_PROVIDER, "pay_to"):
        assert detail not in response.text


async def test_older_payments_follow_on_the_next_page(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(own_payments_module, "PAGE_SIZE", 2)
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        for _ in range(3):  # paid for one after another, each switched on by its button
            request = await bring_to(client, payer, RequestState.APPROVED)
            await send_code(client, payer, None)
            assert request["state"] == "approved"
        first = (await client.get(_path(payer), headers=headers())).json()
        params = {"before": first["next"]}
        second = (await client.get(_path(payer), params=params, headers=headers())).json()
    starts = [item["first_day"] for item in first["items"] + second["items"]]
    assert (len(first["items"]), len(second["items"]), second["next"]) == (2, 1, None)
    assert starts == sorted(starts, reverse=True)


async def test_a_sign_up_cancelled_between_two_payments_leaves_no_gap(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    await signed_up(databases, payer, NOON)
    async with databases.app.begin() as connection:
        await cancel(connection, payer.user_id, NOON)
    kept = await signed_up(databases, payer, NOON + timedelta(minutes=1))
    items = await _at(databases, payer, NOON + timedelta(minutes=2))
    assert [item.request.request_id for item in items] == [kept.request_id]
