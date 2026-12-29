"""The words a plan request uses: its states, and why something can't be done to it (D132)."""

from enum import StrEnum
from typing import Final


class RequestState(StrEnum):
    WAITING_PAYMENT = "waiting_payment"  # signed up, no proof yet
    PROOF_SENT = "proof_sent"  # waits for the admin
    REJECTED = "rejected"  # with a reason; a new proof brings it back to proof_sent
    APPROVED = "approved"  # the code exists; the plan starts by starts_by at the latest
    ACTIVE = "active"  # the code, the button or the days switched the plan on
    CANCELLED = "cancelled"  # by the person, before it was approved
    UNDONE = "undone"  # by the admin, after it was approved


# A person has at most one request in these (payment_requests_one_open).
OPEN_STATES: Final = (
    RequestState.WAITING_PAYMENT,
    RequestState.PROOF_SENT,
    RequestState.REJECTED,
    RequestState.APPROVED,
)
# Open and not approved: the person can still send a proof, or cancel.
UNPAID_STATES: Final = (
    RequestState.WAITING_PAYMENT,
    RequestState.PROOF_SENT,
    RequestState.REJECTED,
)

# Approved and not undone: the money that came in (D143).
PAID_STATES: Final = (RequestState.APPROVED, RequestState.ACTIVE)


def is_code_live(state: RequestState) -> bool:
    """Whether the request's code still switches its plan on: approved, not yet active. Only
    the person may see a live code (bugs 170, 176, 183); a used one is a payment's number."""
    return state == RequestState.APPROVED


class RequestProblem(StrEnum):
    """Why Ava didn't do what was asked. Each has its own way on in the web and the chats."""

    PAYMENT_UNAVAILABLE = "payment_unavailable"  # no bank details on the server
    NEEDS_EMAIL = "needs_email"  # the account has no email yet
    NEEDS_USERNAME = "needs_username"  # no Yosan username chosen yet (D144)
    NEEDS_CONTACT_NUMBER = "needs_contact_number"  # nowhere to reach them yet (D153)
    STILL_PAYING = "still_paying"  # the contact number stays while a paid plan needs it
    ALREADY_OPEN = "already_open"  # one request at a time
    NO_OPEN_REQUEST = "no_open_request"
    ALREADY_APPROVED = "already_approved"  # too late to cancel, or to send a proof
    TOO_MANY_FILES = "too_many_files"  # this try has all the proofs it can hold
    WRONG_STATE = "wrong_state"  # the admin's action doesn't fit the request's state


class PlanRequestError(Exception):
    """Something asked of a plan request that its state doesn't allow."""

    def __init__(self, problem: RequestProblem) -> None:
        super().__init__(problem.value)
        self.problem = problem
