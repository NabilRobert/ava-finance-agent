"""Simulates one holding request (v2 assets, D55), as the steps Yosan records for it.

The steps mirror the real paths: a draft (src/ava/holdings/drafts.py) passes the gate,
checks the assets switch, reads the message, then stores the draft; a confirm
(src/ava/holdings/saves.py) passes the gate, checks the switch, then stores the holding
or its new amount. Both are personal: a holding never belongs to a business.

The rates are assumptions, so the refusal and failure marts have holding rows to show:
someone with assets switched off is refused (D51), a draft past 100 holdings is refused
after the read (AS26), and a message that isn't a holding is answered without a store.
"""

import random
from datetime import datetime

from ava.ids import uuid7
from ava.metadata.vocabulary import (
    ErrorType,
    RefusalReason,
    RequestKind,
    RequestStatus,
    StepKind,
)
from world.runs import (
    GATE_REFUSALS,
    REFUSAL_RATE,
    Caller,
    Outcome,
    Run,
    SimulatedRun,
    finished_request,
)

HOLDING_SHARE = 0.08  # of all requests: holdings change far less often than spending
DRAFT_SHARE = 0.55  # of holding requests; the rest are the ✅ that saves one
ASSETS_OFF_RATE = 0.04  # a holding message from someone who never switched assets on
TOO_MANY_HOLDINGS_RATE = 0.01  # of drafts that read as a holding, and of confirms
NOT_A_HOLDING_RATE = 0.1  # of drafts: "not a holding", "which kind?", or a card number
STORE_FAILURE_RATE = 0.005
# Gates a holding request never meets: not_a_member is a business request's (G4), and
# missing_transaction_fields checks an entry's transaction (G2), which no holding carries.
NEVER_FOR_HOLDINGS = (RefusalReason.NOT_A_MEMBER, RefusalReason.MISSING_TRANSACTION_FIELDS)
PERSONAL_GATE_REFUSALS = tuple(
    reason for reason in GATE_REFUSALS if reason not in NEVER_FOR_HOLDINGS
)


def _gate_refusal(run: Run) -> RefusalReason | None:
    """The gates every request passes, then the assets switch (assets_on_or_refuse)."""
    if run.chance(REFUSAL_RATE):
        return run.rng.choice(PERSONAL_GATE_REFUSALS)
    if run.chance(ASSETS_OFF_RATE):
        return RefusalReason.ASSETS_OFF
    return None


def _store(run: Run) -> RequestStatus:
    error = ErrorType.DATABASE_ERROR if run.chance(STORE_FAILURE_RATE) else None
    if not run.add(StepKind.STORE, run.latency_ms(20), error):
        return RequestStatus.FAILED
    return RequestStatus.SUCCEEDED


def _draft(run: Run) -> Outcome:
    """Read the message with the rules (no model), then keep the draft."""
    kind = RequestKind.HOLDING_DRAFT
    run.add(StepKind.PARSE, run.latency_ms(8))
    if run.chance(NOT_A_HOLDING_RATE):
        return Outcome(kind, RequestStatus.SUCCEEDED)  # answered; nothing kept
    if run.chance(TOO_MANY_HOLDINGS_RATE):
        return Outcome(kind, RequestStatus.REFUSED, RefusalReason.TOO_MANY_HOLDINGS)
    return Outcome(kind, _store(run))


def _confirm(run: Run) -> Outcome:
    """Save the holding. A new one past 100 is refused inside the store step
    (holdings/confirm.py: insert_holding), which then records the step with no error."""
    kind = RequestKind.HOLDING_CONFIRM
    if run.chance(TOO_MANY_HOLDINGS_RATE):
        run.add(StepKind.STORE, run.latency_ms(20))
        return Outcome(kind, RequestStatus.REFUSED, RefusalReason.TOO_MANY_HOLDINGS)
    return Outcome(kind, _store(run))


def simulate_holding_run(rng: random.Random, caller: Caller, started_at: datetime) -> SimulatedRun:
    """One holding draft or confirm by a person, never with a business."""
    personal = Caller(caller.user_id, None)
    run = Run(rng, uuid7(started_at, rng.getrandbits(74)), started_at, slowdown=1.0)
    kind = RequestKind.HOLDING_DRAFT if run.chance(DRAFT_SHARE) else RequestKind.HOLDING_CONFIRM
    run.add(StepKind.GATE, run.latency_ms(3))
    refusal = _gate_refusal(run)
    if refusal is not None:
        outcome = Outcome(kind, RequestStatus.REFUSED, refusal)
    elif kind == RequestKind.HOLDING_DRAFT:
        outcome = _draft(run)
    else:
        outcome = _confirm(run)
    return SimulatedRun(finished_request(run, personal, started_at, outcome), run.steps, None)
