"""The JSON of the plan payment routes (D132 to D134), mirrored in `ava_client/payments.py`."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from ava.content.payment_tables import MAX_REJECT_REASON_CHARS
from ava.payments.activation import ActivationStatus
from ava.payments.admin_filters import (
    PaymentChannel,
    PaymentQuery,
    PaymentStanding,
    PaymentStatus,
    PaymentView,
    PaymentWhen,
)
from ava.payments.admin_list import PaymentItem
from ava.payments.bank import PayToResponse
from ava.payments.choices import Choice
from ava.payments.requests import MAX_PROOFS_PER_TRY, PlanRequest
from ava.payments.vocabulary import RequestState, is_code_live
from ava.plans.catalog import SIGN_UP_MONTHS, PlanName

RejectReason = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_REJECT_REASON_CHARS),
]
MAX_SEARCH_CHARS = 100  # longer than any name kept
MAX_TYPED_CODE_CHARS = 20  # "PAKET 12345" and some spaces; longer is no code


class PaymentFilters(BaseModel):
    """What narrows the admin's list (payments/admin_filters.py says what each choice means)."""

    view: PaymentView = "waiting"
    status: PaymentStatus | None = None  # None: every status
    when: PaymentWhen | None = None  # None: any time
    channel: PaymentChannel | None = None  # None: every channel
    q: str = Field(default="", max_length=MAX_SEARCH_CHARS)
    before: uuid.UUID | None = None  # the last request already seen; None: from the newest

    @model_validator(mode="after")
    def _status_and_when_need_all(self) -> Self:
        if self.view != "all" and (self.status is not None or self.when is not None):
            raise ValueError("status and when narrow view=all only: send view=all with them")
        return self

    def query(self) -> PaymentQuery:
        return PaymentQuery(self.view, self.q, self.before, self.status, self.when, self.channel)


class SignUpBody(BaseModel):
    """A sign-up for a paid plan; Gratis is nothing to pay for."""

    plan: Literal[PlanName.PRIBADI]
    months: int

    @field_validator("months")
    @classmethod
    def _is_a_length_sold(cls, months: int) -> int:
        if months not in SIGN_UP_MONTHS:
            raise ValueError(f"months must be one of {SIGN_UP_MONTHS}")
        return months


class ActivationBody(BaseModel):
    """The code's digits, from a chat; null is the web's Aktifkan button."""

    code: Annotated[str, StringConstraints(max_length=MAX_TYPED_CODE_CHARS)] | None


class RejectBody(BaseModel):
    reason: RejectReason


class PlanRequestResponse(BaseModel):
    """One sign-up for a paid plan."""

    request_id: uuid.UUID
    plan: PlanName
    months: int
    amount_minor: int  # whole rupiah (D39)
    currency: str
    state: RequestState
    created_at: datetime
    reject_reason: str | None  # None unless rejected
    code: str | None  # None unless approved and not yet active
    starts_by: date | None  # the first paid day, when it starts by itself; None as `code`
    first_day: date | None  # the paid days; None before approval and after an undo
    active_until: date | None  # the last of them; None as `first_day`
    returned_at: datetime | None  # None: nothing was sent back
    proofs_left: int  # files that can still be sent on this try


class ChoiceResponse(BaseModel):
    """One length they can sign up for."""

    months: int
    amount_minor: int  # whole rupiah (D39)
    currency: str
    first_day: date | None  # if approved today; None on Gratis and in the grace after a plan
    ends_on: date | None  # the last paid day; None as `first_day`


class MyPlanRequestResponse(BaseModel):
    """The person's newest request, and what they need to go on."""

    request: PlanRequestResponse | None  # None: they never signed up
    has_email: bool
    has_username: bool  # False: no Yosan username yet, so a sign-up asks for one (D144)
    # D160: with no Telegram, Yosan can't write first, so after a proof the chats and the
    # Paket page ask them to send "sudah bayar" on WhatsApp.
    has_telegram: bool
    contact_number: str | None  # E.164; None: a sign-up asks for one (D153)
    suggested_number: str | None  # WhatsApp's, to confirm; None: it gave none, or one is given
    can_remove_number: bool  # False while they use or pay for a paid plan, or have none
    # Who runs Yosan and whom to ask for money back (v11, D146, D147); None: the server has
    # none set, so the chats leave the name out and say /lapor instead of a contact.
    operator_name: str | None
    operator_contact: str | None
    can_pay: bool  # False: the server has no bank details yet
    pay_to: PayToResponse | None  # None unless a request of theirs waits for a payment
    choices: list[ChoiceResponse]  # shortest first


class ActivationResponse(BaseModel):
    status: ActivationStatus
    active_until: date | None  # the last paid day; None for wrong_code and no_code


class ProofResponse(BaseModel):
    proof_id: uuid.UUID
    media_type: str


class PaymentItemResponse(BaseModel):
    """One request in the admin's list."""

    request: PlanRequestResponse  # its code is always None here: it is the person's own
    tag: str  # the short tag Proses Yosan shows
    yosan_username: str | None  # None when the agreement they accepted hides it, or not set yet
    display_name: str | None  # None when hidden, or they have none
    telegram_username: str | None  # None when hidden, or their Telegram has no @name
    contact_number: str | None  # E.164, to reach them about this payment; None: none given
    channel: PaymentChannel
    # Whether its paid days cover today, are still to come, or are over; None unless active.
    standing: PaymentStanding | None
    plan_now: PlanName | None  # None while plans are off
    proofs: list[ProofResponse]
    ends_on_if_approved: date | None  # its last day if approved now; None once it can't be


class PaymentListResponse(BaseModel):
    items: list[PaymentItemResponse]
    next: uuid.UUID | None  # send it as `before` for older ones; None at the end
    pay_to: PayToResponse | None  # as people see it; None: not filled in on the server


class WaitingProofsResponse(BaseModel):
    waiting: int  # requests with a proof that wait for Setujui or Tolak: the menu's badge


class DecisionResponse(BaseModel):
    """The request after the admin's action, and whom the web tells on Telegram."""

    request: PlanRequestResponse
    telegram_user_id: int | None  # None: no Telegram, or nothing new to tell
    language: str | None  # None: the default language
    deleted_on: date | None  # a rejection or an undo while frozen for not paying (D160)
    is_opened: bool  # an approval opened the frozen account: open now, nothing to press (D160)


def request_response(request: PlanRequest) -> PlanRequestResponse:
    is_approved = is_code_live(request.state)
    is_rejected = request.state == RequestState.REJECTED
    used = 0 if is_rejected else request.proofs_in_try  # a new try begins after a rejection
    return PlanRequestResponse(
        request_id=request.request_id,
        plan=request.plan,
        months=request.months,
        amount_minor=request.amount_minor,
        currency=request.currency,
        state=request.state,
        created_at=request.created_at,
        reject_reason=request.reject_reason if is_rejected else None,
        code=request.code if is_approved else None,
        starts_by=request.starts_by if is_approved else None,
        first_day=request.first_day,
        active_until=request.last_day,
        returned_at=request.returned_at,
        proofs_left=max(0, MAX_PROOFS_PER_TRY - used),
    )


def choice_response(choice: Choice) -> ChoiceResponse:
    return ChoiceResponse(
        months=choice.months,
        amount_minor=choice.amount_minor,
        currency=choice.currency,
        first_day=choice.first_day,
        ends_on=choice.ends_on,
    )


def item_response(item: PaymentItem) -> PaymentItemResponse:
    # The code goes to the person alone. A search by code needs none in its answer.
    request = request_response(item.request).model_copy(update={"code": None})
    return PaymentItemResponse(
        request=request,
        tag=item.payer.tag,
        yosan_username=item.payer.yosan_username,
        display_name=item.payer.display_name,
        telegram_username=item.payer.telegram_username,
        contact_number=item.contact_number,
        channel=item.channel,
        standing=item.standing,
        plan_now=item.plan_now,
        proofs=[
            ProofResponse(proof_id=proof.proof_id, media_type=proof.media_type)
            for proof in item.proofs
        ],
        ends_on_if_approved=item.ends_on_if_approved,
    )
