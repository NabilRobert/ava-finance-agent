"""Ava's plan payment answers (D132 to D134), as the web, the bot and WhatsApp read them:
`ava/api/payments_models.py`, field for field. Dates and times are ISO text."""

from typing import Literal, TypedDict

type RequestStateName = Literal[
    "waiting_payment", "proof_sent", "rejected", "approved", "active", "cancelled", "undone"
]
type ActivationStatusName = Literal["active", "wrong_code", "no_code", "already_active"]
type PlanNameText = Literal["gratis", "pribadi"]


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
    starts_by: str | None  # the person's day it starts by itself; None as `code`
    active_until: str | None  # the last paid day; None before approval and after an undo
    returned_at: str | None  # None: nothing was sent back
    proofs_left: int  # files that can still be sent on this try


class PayToJson(TypedDict):
    """The account to pay to. Never log it or send it in a message."""

    number: str
    name: str
    provider: str
    qr_url: str | None  # None until there is a merchant QR


class MyPlanRequestJson(TypedDict):
    request: PlanRequestJson | None  # None: they never signed up
    has_email: bool
    can_pay: bool
    pay_to: PayToJson | None  # None unless a request of theirs waits for a payment


class ActivationJson(TypedDict):
    status: ActivationStatusName
    active_until: str | None  # the last paid day; None for wrong_code and no_code


class ProofJson(TypedDict):
    proof_id: str
    media_type: str


class PaymentItemJson(TypedDict):
    """One request in the admin's list."""

    request: PlanRequestJson
    tag: str
    display_name: str | None  # None when hidden, or they have none
    username: str | None  # None when hidden, or they have none
    channel: Literal["telegram", "whatsapp", "web"]
    plan_now: PlanNameText | None  # None while plans are off
    proofs: list[ProofJson]


class PaymentListJson(TypedDict):
    items: list[PaymentItemJson]
    next: str | None  # send it as `before` for older ones; None at the end
    pay_to: PayToJson | None  # None: not filled in on the server


class DecisionJson(TypedDict):
    """The request after the admin's action, and whom the web tells on Telegram."""

    request: PlanRequestJson
    telegram_user_id: int | None  # None: no Telegram, or nothing new to tell
    language: str | None  # None: the default language
