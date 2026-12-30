"""A code rule's bad signs over its last answers, and what they call for (D157).

Two signs, both already stored, and no text or person kept beside them:
- a failed check: a grade that didn't pass on the answer (ask/graders.py). Mostly code's own
  fault, but an answer repeats the person's own words, so FAILED_CHECKS of the last WINDOW
  switch the rule off only from at least FAILED_CHECK_PEOPLE people (bug 255): one person's
  odd entry names can't. From one, one alert;
- a 👎 (ask/answer_feedback.py), an opinion, so THUMBS_DOWN of the last WINDOW switch it off
  only from at least PEOPLE people: one person can't switch a rule off. From fewer, one alert.
The people are counted from the requests' own user_id in the query; nothing new is stored.
Asking again at once is no sign: "kopi bulan ini" then "makan bulan ini" is no complaint,
and without the texts the two can't be told apart.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from sqlalchemy import distinct, exists, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.metadata.code_rules import GUARD_RAILS, CodeRule
from ava.metadata.tables import code_rule_switches, feedback, grades, request_routes, requests
from ava.metadata.vocabulary import Rating, RequestKind

WINDOW: Final = 50  # the last answers looked at
FAILED_CHECKS: Final = 3
FAILED_CHECK_PEOPLE: Final = 2
THUMBS_DOWN: Final = 5
PEOPLE: Final = 3
# fine: nothing to do; switch_off: off, with an alert; alert: an alert, the rule stays on.
type Verdict = Literal["fine", "switch_off", "alert"]


@dataclass(frozen=True)
class Signs:
    answers: int
    failed_checks: int
    thumbs_down: int
    people: int  # how many people gave the 👎
    failed_people: int  # how many people's answers failed a check
    # Where the count started when the signs were read; None: never switched on by hand. The
    # change is written only if it still starts there (bug 256).
    counted_from: datetime | None = None


def verdict_of(rule: CodeRule, signs: Signs) -> Verdict:
    """What the signs call for. A guard rail is never switched off: it alerts instead."""
    too_many_failed = signs.failed_checks >= FAILED_CHECKS
    too_many_thumbs = signs.thumbs_down >= THUMBS_DOWN
    failed_widely = too_many_failed and signs.failed_people >= FAILED_CHECK_PEOPLE
    thumbed_widely = too_many_thumbs and signs.people >= PEOPLE
    if failed_widely or thumbed_widely:
        return "alert" if rule in GUARD_RAILS else "switch_off"
    return "alert" if too_many_failed or too_many_thumbs else "fine"


async def rule_of_request(connection: AsyncConnection, request_id: uuid.UUID) -> CodeRule | None:
    """The rule of the answer a 👎 is on; None: the model's answer, or no route."""
    rule = await connection.scalar(
        select(request_routes.c.rule).where(request_routes.c.request_id == request_id)
    )
    return None if rule is None else CodeRule(rule)


async def signs_of(connection: AsyncConnection, rule: CodeRule) -> Signs:
    """The signs over the rule's last WINDOW answers since it was last switched on."""
    counted_from = await connection.scalar(
        select(code_rule_switches.c.counted_from).where(code_rule_switches.c.rule == rule)
    )
    answers = (
        select(requests.c.request_id, requests.c.user_id)
        .join(request_routes, request_routes.c.request_id == requests.c.request_id)
        .where(request_routes.c.rule == rule, requests.c.kind == RequestKind.ASK)
        .order_by(requests.c.started_at.desc())
        .limit(WINDOW)
    )
    if counted_from is not None:
        answers = answers.where(requests.c.started_at >= counted_from)
    last = answers.subquery()
    failed = exists().where(grades.c.request_id == last.c.request_id, grades.c.passed.is_(False))
    down = exists().where(
        feedback.c.request_id == last.c.request_id, feedback.c.rating == Rating.DOWN
    )
    row = (
        await connection.execute(
            select(
                func.count(),
                func.count().filter(failed),
                func.count().filter(down),
                func.count(distinct(last.c.user_id)).filter(down),
                func.count(distinct(last.c.user_id)).filter(failed),
            ).select_from(last)
        )
    ).one()
    return Signs(
        answers=row[0],
        failed_checks=row[1],
        thumbs_down=row[2],
        people=row[3],
        failed_people=row[4],
        counted_from=counted_from,
    )
