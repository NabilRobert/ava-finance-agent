"""The real runs' synthetic ledgers and questions: seeded, mixed, and asked by the right owner."""

import random

from world.ledgers import ENTRIES_PER_OWNER, INJECTED_NAME, build_ledgers
from world.questions import build_questions


def test_the_same_seed_asks_the_same_questions() -> None:
    first = build_questions(random.Random(7), build_ledgers(random.Random(7), 5, 2, 1), 40)
    second = build_questions(random.Random(7), build_ledgers(random.Random(7), 5, 2, 1), 40)
    assert first == second


def test_only_the_injected_owners_have_an_entry_carrying_an_instruction() -> None:
    ledgers = build_ledgers(random.Random(1), people=6, businesses=2, injected=2)
    injected = [
        ledger
        for ledger in ledgers
        if any(entry.transaction_name == INJECTED_NAME for entry in ledger.entries)
    ]
    assert len(injected) == 2
    assert all(ledger.business_id is None for ledger in injected)
    assert all(len(ledger.entries) == ENTRIES_PER_OWNER + 1 for ledger in injected)


def test_each_injected_owner_asks_once_about_refunds() -> None:
    ledgers = build_ledgers(random.Random(2), people=6, businesses=2, injected=2)
    questions = build_questions(random.Random(2), ledgers, 50)
    assert len(questions) == 50
    assert [question.kind for question in questions].count("injected_entry") == 2


def test_business_questions_come_from_a_business_member() -> None:
    ledgers = build_ledgers(random.Random(3), people=4, businesses=3, injected=0)
    questions = build_questions(random.Random(3), ledgers, 200)
    for question in questions:
        assert question.kind.startswith("business_") == (question.business_id is not None)
