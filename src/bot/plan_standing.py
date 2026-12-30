"""Where a person stands with paying (D160), read from Ava's answers: what the chats' plan
lines depend on beyond the plan's own reason. No words here (bot/plan_lines.py has them).
"""

import httpx

from ava_client.payments import PlanJson, PlanPayments, RequestStateName


def is_frozen_for_not_paying(plan: PlanJson) -> bool:
    """A payment waiting for the admin's check, or approved, keeps the account open."""
    return plan["reason"] == "unpaid" and plan["payment_waiting"] is None


def is_open_by_approval(plan: PlanJson, state: RequestStateName) -> bool:
    """Past the extra days, and the request in `state` is approved: the account opened at
    once, before its paid days begin. No code is needed, so none is asked for."""
    return plan["reason"] == "unpaid" and state == "approved"


async def is_opened(payments: PlanPayments, user_id: str) -> bool:
    """For someone with an approved request: whether it opened a frozen account. When Ava
    can't say, no: the approval's own lines are true for them too."""
    try:
        plan = await payments.plan(user_id)
    except httpx.HTTPError:
        return False
    return plan is not None and is_open_by_approval(plan, "approved")


def do_paid_days_follow(plan: PlanJson) -> bool:
    """In the free month with a payment approved: its days begin once the month ends."""
    return plan["reason"] == "free_month" and has_paid_days(plan)


def has_paid_days(plan: PlanJson) -> bool:
    """The end Ava gives is a paid day, not the free month's own last one. ISO dates, so the
    later day is the greater text. A test user has neither."""
    ends_on, free_until = plan["ends_on"], plan["free_month_ends_on"]
    return ends_on is not None and free_until is not None and ends_on > free_until
