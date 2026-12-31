"""Setujui, Tolak, Batalkan and Dikembalikan (D132): each once, however often it is
pressed, with the right person told and nothing private in the log."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import Column, func, select

from ava.agreement import CURRENT_VERSION
from ava.content.payment_tables import payment_requests
from ava.content.plan_tables import paid_periods
from ava.payments import decisions
from ava.payments.admin_filters import admins_day
from ava.payments.vocabulary import RequestState
from ava.plans.unpaid_decision import NOTICE

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.payments import (
    FAKE_NAME,
    FAKE_NUMBER,
    Payer,
    add_payer,
    add_telegram,
    add_whatsapp,
    bring_to,
    decide,
    paying_ava,
    post_sign_up,
    request_states,
    send_code,
    send_proof,
)
from ...support.plans import JAKARTA

REASON = "Fotonya buram"


async def _with_a_proof(client: httpx.AsyncClient, payer: Payer) -> str:
    request_id = (await post_sign_up(client, payer)).json()["request_id"]
    await send_proof(client, payer)
    return request_id


async def _periods(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        found = await connection.scalar(select(func.count()).select_from(paid_periods))
    return found or 0


async def _owes_whatsapp(
    databases: Databases,
    payer: Payer,
    mark: Column[datetime] = payment_requests.c.whatsapp_notice_due_at,
) -> bool:
    async with databases.owner.connect() as connection:
        due_at = await connection.scalar(
            select(mark).where(payment_requests.c.user_id == payer.user_id)
        )
    return due_at is not None


async def test_approving_gives_a_five_digit_code_and_names_whom_to_tell(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Contoh Orang", CURRENT_VERSION)
    async with paying_ava(databases) as client:
        done = (await decide(client, await _with_a_proof(client, payer), "approve")).json()
        mine = (await client.get(payer.path, headers=headers())).json()["request"]
    code = done["request"]["code"]
    assert (done["request"]["state"], len(code), code.isdigit()) == ("approved", 5, True)
    assert isinstance(done["telegram_user_id"], int)
    assert mine["code"] == code  # the page shows it with its copy button
    assert mine["starts_by"] is not None


async def test_approving_again_keeps_the_code_and_tells_nobody_twice(databases: Databases) -> None:
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Contoh Orang", CURRENT_VERSION)
    async with paying_ava(databases) as client:
        request_id = await _with_a_proof(client, payer)
        both = await asyncio.gather(*(decide(client, request_id, "approve") for _ in range(2)))
    first, second = [each.json() for each in both]
    assert first["request"]["code"] == second["request"]["code"]
    told = [each["telegram_user_id"] for each in (first, second)]
    assert sorted(each is None for each in told) == [False, True]
    assert await _periods(databases) == 1


async def test_two_people_never_get_the_same_code(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    drawn = iter([1, 1, 1, 2])  # the second person's first two draws are taken

    def draw(_limit: int) -> int:
        return next(drawn)

    monkeypatch.setattr(decisions.secrets, "randbelow", draw)
    codes: list[str] = []
    async with paying_ava(databases) as client:
        for payer in [await add_payer(databases) for _ in range(2)]:
            done = await decide(client, await _with_a_proof(client, payer), "approve")
            codes.append(done.json()["request"]["code"])
    assert codes == ["10002", "10003"]


@pytest.mark.parametrize(("drawn", "code"), [(0, "10001"), (8, "10009"), (80_999, "99999")])
async def test_no_code_ends_in_a_zero_as_prices_do(
    databases: Databases, monkeypatch: pytest.MonkeyPatch, drawn: int, code: str
) -> None:
    def draw(limit: int) -> int:
        assert drawn < limit == 81_000
        return drawn

    monkeypatch.setattr(decisions.secrets, "randbelow", draw)
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        done = await decide(client, await _with_a_proof(client, payer), "approve")
    assert done.json()["request"]["code"] == code


async def test_a_rejection_gives_the_reason_and_a_way_to_send_a_new_proof(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = await _with_a_proof(client, payer)
        await decide(client, request_id, "reject", {"reason": REASON})
        mine = (await client.get(payer.path, headers=headers())).json()["request"]
        resent = await send_proof(client, payer)
        approved = await decide(client, request_id, "approve")
    assert (mine["state"], mine["reject_reason"], mine["proofs_left"]) == ("rejected", REASON, 3)
    assert resent.json()["state"] == "proof_sent"
    assert approved.json()["request"]["state"] == "approved"


@pytest.mark.parametrize("body", [{}, {"reason": "   "}, {"reason": "x" * 201}])
async def test_a_rejection_needs_a_short_reason(databases: Databases, body: dict[str, str]) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        response = await decide(client, await _with_a_proof(client, payer), "reject", body)
    assert response.status_code == 422
    assert await request_states(databases, payer) == ["proof_sent"]


@pytest.mark.parametrize("is_active", [True, False])
async def test_undoing_an_approval_ends_the_plan_and_keeps_the_record(
    databases: Databases, is_active: bool
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = await _with_a_proof(client, payer)
        code = (await decide(client, request_id, "approve")).json()["request"]["code"]
        if is_active:
            await send_code(client, payer, code)
        undone = (await decide(client, request_id, "undo")).json()
        old_code = (await send_code(client, payer, code)).json()
        again = await post_sign_up(client, payer)
    assert (undone["request"]["state"], undone["request"]["active_until"]) == ("undone", None)
    assert await _periods(databases) == 0
    assert old_code["status"] == "no_code"
    assert again.status_code == 201


async def test_marking_a_payment_returned_leaves_the_plan_on(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = await _with_a_proof(client, payer)
        await decide(client, request_id, "approve")
        first = (await decide(client, request_id, "returned")).json()["request"]
        again = (await decide(client, request_id, "returned")).json()["request"]
    assert first["returned_at"] is not None
    assert again["returned_at"] == first["returned_at"]
    assert (first["state"], await _periods(databases)) == ("approved", 1)


async def test_a_payment_seen_in_the_bank_is_approved_without_a_proof(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        done = (await decide(client, request_id, "approve")).json()["request"]
    assert (done["state"], len(done["code"])) == ("approved", 5)


async def test_a_rejection_can_be_turned_into_an_approval(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = await _with_a_proof(client, payer)
        await decide(client, request_id, "reject", {"reason": REASON})
        done = (await decide(client, request_id, "approve")).json()["request"]
    assert (done["state"], done["reject_reason"]) == ("approved", None)


@pytest.mark.parametrize("action", ["approve", "reject", "undo"])
async def test_nothing_reopens_a_cancelled_request(databases: Databases, action: str) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        await client.delete(payer.path, headers=headers())
        response = await decide(client, request_id, action, {"reason": REASON})
    assert (response.status_code, response.json()["reason"]) == (409, "wrong_state")


@pytest.mark.parametrize("action", ["reject", "undo", "returned"])
async def test_an_action_with_nothing_to_act_on_is_refused(
    databases: Databases, action: str
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        response = await decide(client, request_id, action, {"reason": REASON})
    assert (response.status_code, response.json()["reason"]) == (409, "wrong_state")


async def test_a_request_nobody_made_is_not_found(databases: Databases) -> None:
    async with paying_ava(databases) as client:
        response = await decide(client, str(uuid.uuid4()), "approve")
    assert response.status_code == 404


async def test_a_decision_is_told_on_every_channel_the_person_has(databases: Databases) -> None:
    only_whatsapp, has_both = await add_payer(databases), await add_payer(databases)
    only_telegram = await add_payer(databases)
    for payer in (only_whatsapp, has_both):
        await add_whatsapp(databases, payer.user_id)
    for payer in (only_telegram, has_both):
        await add_telegram(databases, payer.user_id, "Contoh Orang", CURRENT_VERSION)
    told: list[tuple[bool, bool]] = []
    async with paying_ava(databases) as client:
        for payer in (only_whatsapp, only_telegram, has_both):
            done = await decide(client, await _with_a_proof(client, payer), "approve")
            is_on_telegram = done.json()["telegram_user_id"] is not None
            told.append((is_on_telegram, await _owes_whatsapp(databases, payer)))
    assert told == [(False, True), (True, False), (True, True)]


async def test_an_undo_is_told_once_as_the_other_decisions_are(databases: Databases) -> None:
    payer = await add_payer(databases)
    await add_whatsapp(databases, payer.user_id)
    await add_telegram(databases, payer.user_id, "Contoh Orang", CURRENT_VERSION)
    async with paying_ava(databases) as client:
        active = await bring_to(client, payer, RequestState.ACTIVE)
        assert not await _owes_whatsapp(databases, payer)  # their code answered the approval
        request_id = str(active["request_id"])
        undone = [(await decide(client, request_id, "undo")).json() for _ in range(2)]
    assert [each["telegram_user_id"] is not None for each in undone] == [True, False]
    assert await _owes_whatsapp(databases, payer)


async def test_a_return_is_told_once_on_every_channel(databases: Databases) -> None:
    payer = await add_payer(databases)
    await add_whatsapp(databases, payer.user_id)
    await add_telegram(databases, payer.user_id, "Contoh Orang", CURRENT_VERSION)
    async with paying_ava(databases) as client:
        active = await bring_to(client, payer, RequestState.ACTIVE)
        request_id = str(active["request_id"])
        done = [(await decide(client, request_id, "returned")).json() for _ in range(2)]
    assert [each["telegram_user_id"] is not None for each in done] == [True, False]
    assert await _owes_whatsapp(databases, payer, payment_requests.c.whatsapp_return_due_at)


async def test_a_return_with_no_whatsapp_leaves_nothing_owed_there(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        active = await bring_to(client, payer, RequestState.ACTIVE)
        await decide(client, str(active["request_id"]), "returned")
    assert not await _owes_whatsapp(databases, payer, payment_requests.c.whatsapp_return_due_at)


async def test_each_decision_is_on_the_persons_bell_once_and_never_the_code(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = await _with_a_proof(client, payer)
        for _ in range(2):
            await decide(client, request_id, "reject", {"reason": REASON})
        approved = (await decide(client, request_id, "approve")).json()["request"]
        for action in ("approve", "undo", "undo", "returned", "returned"):
            await decide(client, request_id, action)
        response = await client.get(f"/v1/people/{payer.user_id}/bell", headers=headers())
    every_notice = list(reversed(response.json()["notices"]))
    kinds = [each["kind"] for each in every_notice]
    # D160: the payer is frozen, so the approval opens the account again, right after it.
    assert kinds[1:3] == ["payment_approved", "plan_active_again"]
    notices = [each for each in every_notice if each["kind"] != "plan_active_again"]
    about = {"request_id": request_id, "plan": "pribadi", "months": 1}
    # Long frozen, so each refusal gives 7 more days on their own calendar (Jakarta's).
    deleted_on = (datetime.now(ZoneInfo(JAKARTA)).date() + NOTICE).isoformat()
    no_days = {"starts_by": None, "active_until": None, "deleted_on": deleted_on}
    assert [(each["kind"], each["values"]) for each in notices] == [
        ("payment_rejected", {**about, **no_days, "reason": REASON}),
        (
            "payment_approved",
            {
                **about,
                "starts_by": approved["starts_by"],
                "active_until": approved["active_until"],
            },
        ),
        ("payment_undone", {**about, **no_days}),
        ("payment_returned", {**about, "returned_on": admins_day(datetime.now(UTC)).isoformat()}),
    ]
    assert approved["code"] not in response.text


@pytest.mark.parametrize("action", ["reject", "undo"])
async def test_a_refused_payment_names_no_deletion_day_while_the_account_isnt_frozen(
    databases: Databases, action: str
) -> None:
    payer = await add_payer(databases, joined=datetime.now(UTC))  # in the free month
    async with paying_ava(databases) as client:
        request_id = await _with_a_proof(client, payer)
        if action == "undo":
            await decide(client, request_id, "approve")
        body = {"reason": REASON} if action == "reject" else None
        done = (await decide(client, request_id, action, body)).json()
        bell = await client.get(f"/v1/people/{payer.user_id}/bell", headers=headers())
    assert done["deleted_on"] is None
    assert "deleted_on" not in bell.json()["notices"][0]["values"]


async def test_the_admins_actions_need_the_admins_key(databases: Databases) -> None:
    path = f"/v1/admin/payments/{uuid.uuid4()}"
    async with paying_ava(databases) as client:
        answers = [
            await client.post(f"{path}/{action}", json={"reason": REASON}, headers=headers())
            for action in ("approve", "reject", "undo", "returned")
        ]
        answers.append(await client.get("/v1/admin/payments", headers=headers()))
    assert [answer.status_code for answer in answers] == [401] * 5


async def test_no_log_line_holds_a_code_a_name_a_reason_or_the_bank_details(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Contoh Orang", CURRENT_VERSION)
    async with paying_ava(databases) as client:
        request_id = await _with_a_proof(client, payer)
        await decide(client, request_id, "reject", {"reason": REASON})
        await send_proof(client, payer)
        code = (await decide(client, request_id, "approve")).json()["request"]["code"]
        await send_code(client, payer, code)
    ours = "\n".join(
        record.getMessage() for record in caplog.records if record.name.startswith("ava")
    )
    assert request_id in ours  # the admin's actions are logged, by id
    for private in (code, "Contoh Orang", REASON, FAKE_NUMBER, FAKE_NAME):
        assert private not in ours


@pytest.mark.parametrize("state", list(RequestState))
async def test_every_state_is_reached_through_the_routes(
    databases: Databases, state: RequestState
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        assert (await bring_to(client, payer, state))["state"] == state
