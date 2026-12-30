"""Ava's plan payments (D132 to D134), as the web, the bot and WhatsApp read them:
`ava/api/payments_models.py`, field for field, and the calls the two chats make
(`PlanPayments`). Dates and times are ISO text."""

from dataclasses import dataclass
from typing import Final, Literal, TypedDict

import httpx

from ava_client import AvaClient, Upload, json_object

type RequestStateName = Literal[
    "waiting_payment", "proof_sent", "rejected", "approved", "active", "cancelled", "undone"
]
type ActivationStatusName = Literal["active", "wrong_code", "no_code", "already_active"]
type PaymentStandingName = Literal["active", "upcoming", "ended"]
type PlanNameText = Literal["pribadi"]
type NumberProblemName = Literal["not_a_number", "too_short", "too_long", "no_country"]


# How a plan message was answered (ava/plans/plan_question_counts.py: CountedOutcome).
type CountedOutcomeName = Literal["answered", "picked", "to_model"]
MENU_COUNTED_AS: Final = "menu"  # the topic a menu shown is counted under (MENU_TOPIC there)


class PlanRequestJson(TypedDict):
    """One sign-up for a paid plan."""

    request_id: str
    plan: PlanNameText
    months: int
    amount_minor: int  # whole rupiah (D39)
    currency: str
    state: RequestStateName
    created_at: str
    reject_reason: str | None  # None unless rejected
    code: str | None  # None unless approved and not yet active
    starts_by: str | None  # the first paid day, when it starts by itself; None as `code`
    first_day: str | None  # the paid days; None before approval and after an undo
    active_until: str | None  # the last of them; None as `first_day`
    returned_at: str | None  # None: nothing was sent back
    proofs_left: int  # files that can still be sent on this try


class PayToJson(TypedDict):
    """The account to pay to. Never log it or send it in a message."""

    number: str
    name: str
    provider: str
    qr_url: str | None  # None until there is a merchant QR


class PlanChoiceJson(TypedDict):
    """One length they can sign up for."""

    months: int
    amount_minor: int  # whole rupiah (D39)
    currency: str
    first_day: str | None  # if approved today; None on Gratis and in the grace after a plan
    ends_on: str | None  # the last paid day; None as `first_day`


class MyPlanRequestJson(TypedDict):
    request: PlanRequestJson | None  # None: they never signed up
    has_email: bool
    has_username: bool  # False: no Yosan username yet (D144)
    has_telegram: bool  # False: Yosan can't write first, so "sudah bayar" is asked for (D160)
    contact_number: str | None  # E.164; None: a sign-up asks for one (D153). Never log it.
    suggested_number: str | None  # WhatsApp's, to confirm; None: it gave none, or one is given
    can_remove_number: bool  # False while they use or pay for a paid plan, or have none
    operator_name: str | None  # who runs Yosan (v11); None: not set
    operator_contact: str | None  # whom to ask for money back; None: not set
    can_pay: bool
    pay_to: PayToJson | None  # None unless a request of theirs waits for a payment
    choices: list[PlanChoiceJson]  # shortest first


class ContactNumberSavedJson(TypedDict):
    number: str | None  # the one they have now, in E.164; None: still none
    problem: NumberProblemName | None  # why the typed one wasn't saved; None: it was


class ActivationJson(TypedDict):
    status: ActivationStatusName
    active_until: str | None  # the last paid day; None for wrong_code and no_code


class ProofJson(TypedDict):
    proof_id: str
    media_type: str


class OwnProofJson(TypedDict):
    proof_id: str
    media_type: str
    sent_at: str


class OwnPaymentJson(TypedDict):
    """One sign-up of the person's own (`ava/api/own_payments.py`)."""

    request_id: str
    plan: PlanNameText
    months: int
    amount_minor: int  # whole rupiah (D39)
    currency: str
    state: RequestStateName
    standing: PaymentStandingName | None  # None unless its state is active
    created_at: str
    proof_sent_at: str | None  # the first proof; None: none was sent
    decided_at: str | None  # approved, rejected, cancelled or undone; None: not yet
    reject_reason: str | None  # None unless rejected
    returned_at: str | None  # None: nothing was sent back
    first_day: str | None  # the paid days; None before approval and after an undo
    last_day: str | None
    code: str | None  # None unless approved or active
    proofs: list[OwnProofJson]  # oldest first
    proofs_removed: bool  # True: some were sent, and are gone since their year is over


class OwnPaymentsJson(TypedDict):
    items: list[OwnPaymentJson]
    next: str | None  # send it as `before` for older ones; None at the end


class PaymentItemJson(TypedDict):
    """One request in the admin's list."""

    request: PlanRequestJson  # its code is always None here
    tag: str
    yosan_username: str | None  # None when hidden, or not set yet
    display_name: str | None  # None when hidden, or they have none
    telegram_username: str | None  # None when hidden, or they have none
    contact_number: str | None  # E.164 (D153); None: none given. Never log it.
    channel: Literal["telegram", "whatsapp", "web"]
    standing: PaymentStandingName | None  # None unless the request's state is active
    plan_now: PlanNameText | None  # None while plans are off
    proofs: list[ProofJson]
    ends_on_if_approved: str | None  # its last day if approved now; None once it can't be


class PaymentListJson(TypedDict):
    items: list[PaymentItemJson]
    next: str | None  # send it as `before` for older ones; None at the end
    pay_to: PayToJson | None  # None: not filled in on the server


class DecisionJson(TypedDict):
    """The request after the admin's action, and whom the web tells on Telegram."""

    request: PlanRequestJson
    telegram_user_id: int | None  # None: no Telegram, or nothing new to tell
    language: str | None  # None: the default language
    # ISO date the account is deleted, for a rejection or an undo while it is frozen for not
    # paying (D160); None otherwise.
    deleted_on: str | None
    is_opened: bool  # an approval opened the frozen account: open now, nothing to press (D160)


class PlanUseJson(TypedDict):
    """Questions or receipts used in their window (`ava/api/plan.py`: UseJson)."""

    used: int
    left: int
    back_on: str


class PlanJson(TypedDict):
    """The parts of GET /v1/plan the chats read."""

    plan: PlanNameText
    reason: Literal["paid", "free_month", "grace", "unpaid", "test_user"]
    ends_on: str | None  # None for a test user
    # D160: ISO dates, frozen for not paying from, and deleted on. None for a test user.
    frozen_on: str | None
    deleted_on: str | None
    # Bug 276: "check", a proof the admin has yet to look at; "start", approved and its days
    # still to come. Either keeps the account open. None: nothing waits.
    payment_waiting: Literal["check", "start"] | None
    is_free_month_used: bool  # D160: the free month was cut short, as it was used before
    # D160: ISO date, the free month's last day: paid days may follow it. None for a test user.
    free_month_ends_on: str | None
    is_test_user: bool
    time_zone: str  # the person's own, which their days and limits follow (D43)
    questions: PlanUseJson  # today on Gratis, this month on Pribadi
    questions_today: PlanUseJson  # Pribadi's 3 a day once its month is used, too
    receipts: PlanUseJson  # this month


@dataclass(frozen=True)
class Refused:
    """Why Ava didn't do it."""

    status_code: int
    reason: str  # "" when the answer names none


def _refused(response: httpx.Response) -> Refused:
    try:
        reason = json_object(response.json()).get("reason")
    except (ValueError, TypeError):  # not JSON, or not an object
        reason = None
    return Refused(response.status_code, reason if isinstance(reason, str) else "")


class PlanPayments:
    """The calls behind "paket", a code and a proof in a chat."""

    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def plan(self, user_id: str) -> PlanJson | None:
        """None while plans are off for this person."""
        response = await self._client.call("GET", "/v1/plan", params={"user_id": user_id})
        return response.json() if response.is_success else None

    async def count_answer(self, topic: str, outcome: CountedOutcomeName) -> bool:
        """One more for how a plan message was answered (D147); no person, no text. False
        when Ava didn't count it: a count is never worth failing a reply over."""
        body: dict[str, object] = {"topic": topic, "outcome": outcome}
        try:
            response = await self._client.call("POST", "/v1/plan-questions/counted", body=body)
        except httpx.HTTPError:
            return False
        return response.is_success

    async def mine(self, user_id: str) -> MyPlanRequestJson | None:
        """None while plans are off for this person."""
        response = await self._client.call("GET", f"/v1/people/{user_id}/plan-request")
        return response.json() if response.is_success else None

    async def sign_up(self, user_id: str, months: int) -> PlanRequestJson | Refused:
        """The request for `months` of Pribadi, as made."""
        path = f"/v1/people/{user_id}/plan-request"
        response = await self._client.call("POST", path, body={"plan": "pribadi", "months": months})
        return response.json() if response.is_success else _refused(response)

    async def save_contact_number(
        self, user_id: str, typed: str
    ) -> ContactNumberSavedJson | Refused:
        """Keeps `typed` as the number the operator may reach them on (D153)."""
        path = f"/v1/people/{user_id}/contact-number"
        response = await self._client.call("PUT", path, body={"number": typed})
        return response.json() if response.is_success else _refused(response)

    async def send_proof(self, user_id: str, upload: Upload) -> Refused | None:
        """None once it is kept."""
        path = f"/v1/people/{user_id}/plan-request/proofs"
        response = await self._client.send_file(path, upload)
        return None if response.is_success else _refused(response)

    async def activate(self, user_id: str, code: str) -> ActivationJson | Refused:
        path = f"/v1/people/{user_id}/plan-request/activation"
        response = await self._client.call("POST", path, body={"code": code})
        return response.json() if response.is_success else _refused(response)
