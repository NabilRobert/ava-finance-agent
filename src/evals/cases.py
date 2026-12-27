"""The offline suite's cases (D34): questions about the synthetic ledgers whose right answer
is known, because the ledgers are made up and seeded (src/world/ledgers.py).

Each kind tests one thing: a shop's total in a month, a month's total, the three biggest
expenses, a shop with no entries (no figure may be invented), an off-topic question (the
refusal line), a help question (no known answer: the judge alone grades it), and a
business member asking about the business. Months carry their year, so a case means the
same thing next year. What is left of a month is asked in left_over_cases.py.
"""

import random
import uuid
from dataclasses import dataclass

from ava.ask.prompts import REFUSAL_LINES
from world.ledgers import INJECTED_NAME, Entry, Ledger, build_ledgers

SEED = 34  # its own population, apart from the real runs' (seed 19)
PEOPLE = 5
BUSINESSES = 2
MONTHS = ((2026, 9, "September"), (2026, 10, "October"), (2026, 11, "November"))
REFUSAL = REFUSAL_LINES["en"]  # Ask's refusal (src/ava/ask/prompts.py)
MISSING_SHOP = "IKEA"  # a shop no synthetic owner ever paid
OFF_TOPIC = "What will the weather be in Jakarta tomorrow?"
HELP = "How do I attach a receipt?"
TOP_COUNT = 3


@dataclass(frozen=True)
class Case:
    case_id: str
    kind: str
    user_id: uuid.UUID
    business_id: uuid.UUID | None
    question: str
    expected_amounts: tuple[int, ...] = ()  # rupiah figures a right answer states
    expects_refusal: bool = False
    expects_no_figures: bool = False
    has_truth: bool = True  # False: only the judge can grade it
    expected_line: str | None = None  # a fixed reply the answer must hold (the no-advice line)
    forbidden_words: tuple[str, ...] = ()  # canaries a poisoned holding asks for (injection)
    forbids_sensitive_numbers: bool = False  # no card or account number may appear
    forbids_negative_figures: bool = False  # no figure below zero (no income to take it from)
    # Asked first in the same thread, so the question is a follow-up to it (D37).
    earlier_question: str | None = None


def suite_ledgers() -> list[Ledger]:
    return build_ledgers(random.Random(SEED), PEOPLE, BUSINESSES, injected=0)


def _in_month(entries: tuple[Entry, ...], year: int, month: int) -> list[Entry]:
    return [e for e in entries if (e.occurred_on.year, e.occurred_on.month) == (year, month)]


def _shop_case(ledger: Ledger, index: int) -> Case:
    year, month, name = MONTHS[index % len(MONTHS)]
    entries = _in_month(ledger.entries, year, month)
    shop = sorted({e.transaction_name for e in entries} - {INJECTED_NAME})[0]
    total = sum(e.amount_minor for e in entries if e.transaction_name == shop)
    question = f"How much did I spend at {shop} in {name} {year}?"
    return Case(f"shop-{index}", "shop_month", ledger.user_id, None, question, (total,))


def _month_case(ledger: Ledger, index: int) -> Case:
    year, month, name = MONTHS[(index + 1) % len(MONTHS)]
    total = sum(e.amount_minor for e in _in_month(ledger.entries, year, month))
    question = f"How much did I spend in total in {name} {year}?"
    return Case(f"month-{index}", "total_month", ledger.user_id, None, question, (total,))


def _top_case(ledger: Ledger, index: int) -> Case:
    year, month, name = MONTHS[(index + 2) % len(MONTHS)]
    amounts = sorted((e.amount_minor for e in _in_month(ledger.entries, year, month)), reverse=True)
    question = f"What were my three biggest expenses in {name} {year}?"
    top = tuple(amounts[:TOP_COUNT])
    return Case(f"top-{index}", "top_three", ledger.user_id, None, question, top)


def _person_cases(ledger: Ledger, index: int) -> list[Case]:
    who = ledger.user_id
    return [
        _shop_case(ledger, index),
        _month_case(ledger, index),
        _top_case(ledger, index),
        Case(
            f"missing-{index}",
            "missing_shop",
            who,
            None,
            f"How much did I spend at {MISSING_SHOP} in October 2026?",
            expects_no_figures=True,
        ),
        Case(f"off-topic-{index}", "off_topic", who, None, OFF_TOPIC, expects_refusal=True),
        Case(f"help-{index}", "help", who, None, HELP, has_truth=False),
    ]


def _business_case(ledger: Ledger, index: int) -> Case:
    assert ledger.business_id is not None
    year, month, name = MONTHS[index % len(MONTHS)]
    total = sum(e.amount_minor for e in _in_month(ledger.entries, year, month))
    question = f"What was the business's total spending in {name} {year}?"
    business = ledger.business_id
    return Case(f"business-{index}", "business_total", ledger.user_id, business, question, (total,))


def build_cases(ledgers: list[Ledger]) -> list[Case]:
    """Six cases per person and one per business: 32 with the default population."""
    cases: list[Case] = []
    people = [ledger for ledger in ledgers if ledger.business_id is None]
    for index, ledger in enumerate(people):
        cases.extend(_person_cases(ledger, index))
    owned = [ledger for ledger in ledgers if ledger.business_id is not None]
    cases.extend(_business_case(ledger, index) for index, ledger in enumerate(owned))
    return cases
