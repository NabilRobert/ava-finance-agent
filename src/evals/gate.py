"""The suite's regression gate (D34): did a candidate run get answers right less often?

Gate v2 from agent-eval-harness (agent_eval/compare.py at c7ad5e0, ADR-001 amended
2026-10-24), copied because the harness pins versions Ava can't share: a pooled
two-proportion z-test on passes, one-sided, flagging at z > 1.96, plus any case that went
from always right to never right with at least 5 tries on each side. Closed form: the
same two runs always get the same verdict.
"""

import math
from dataclasses import dataclass

Z_CRITICAL = 1.96  # one-sided alpha = 0.025
BROKEN_MIN_TRIALS = 5
EXIT_OK, EXIT_REGRESSION, EXIT_UNDECIDED = 0, 1, 2

Counts = dict[str, tuple[int, int]]  # case id -> (right, graded)


@dataclass(frozen=True)
class Verdict:
    exit_code: int
    z: float
    change: float  # candidate's pooled pass rate minus the baseline's
    low: float
    high: float
    broken: list[str]
    note: str


def pooled_test(base: Counts, cand: Counts, cases: list[str]) -> tuple[float, float, float]:
    """(z, low, high): z for "the candidate passes less often", with attempts pooled across
    the shared cases; (low, high) is the 95% Wald interval of the change in pass rate."""
    base_passes, base_tries = sum(base[c][0] for c in cases), sum(base[c][1] for c in cases)
    cand_passes, cand_tries = sum(cand[c][0] for c in cases), sum(cand[c][1] for c in cases)
    base_rate, cand_rate = base_passes / base_tries, cand_passes / cand_tries
    pooled = (base_passes + cand_passes) / (base_tries + cand_tries)
    null_error = math.sqrt(pooled * (1 - pooled) * (1 / base_tries + 1 / cand_tries))
    z = (base_rate - cand_rate) / null_error if null_error > 0 else 0.0
    error = math.sqrt(
        base_rate * (1 - base_rate) / base_tries + cand_rate * (1 - cand_rate) / cand_tries
    )
    change = cand_rate - base_rate
    return z, change - Z_CRITICAL * error, change + Z_CRITICAL * error


def broken_cases(base: Counts, cand: Counts, cases: list[str]) -> list[str]:
    return [
        case
        for case in cases
        if base[case][1] >= BROKEN_MIN_TRIALS
        and cand[case][1] >= BROKEN_MIN_TRIALS
        and base[case][0] == base[case][1]
        and cand[case][0] == 0
    ]


def compare(base: Counts, cand: Counts) -> Verdict:
    shared = sorted(case for case in base.keys() & cand.keys() if base[case][1] and cand[case][1])
    if not shared:
        return Verdict(EXIT_UNDECIDED, 0.0, 0.0, 0.0, 0.0, [], "the runs share no graded case")
    z, low, high = pooled_test(base, cand, shared)
    broken = broken_cases(base, cand, shared)
    change = (low + high) / 2
    if z > Z_CRITICAL or broken:
        return Verdict(EXIT_REGRESSION, z, change, low, high, broken, "regression")
    return Verdict(EXIT_OK, z, change, low, high, broken, "no regression")
