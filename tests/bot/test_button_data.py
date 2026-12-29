"""Every button's data fits Telegram's 64 bytes with the longest real values, and buttons
already sent in people's chats, in the strings the bot used before CallbackData, still
read the same."""

import itertools
import math
import uuid

import pytest
from aiogram.filters.callback_data import CallbackData

from ava.parsing.amount import MAX_ENTRY_RUPIAH, Currency
from ava.parsing.keywords import INCOME_CATEGORIES, SPENDING_CATEGORIES
from ava.parsing.plan_questions import PlanTopic
from ava.people.businesses import INVITE_TOKEN_BYTES
from bot.button_data import (
    AcceptTerms,
    AcceptTermsToJoin,
    DeclineTerms,
    DeleteAnswer,
    DropDraft,
    EditAmount,
    EditRupiahAmount,
    PickAmount,
    PickCategory,
    PickPlanTopic,
    RateAnswer,
    RenameDraft,
    SaveDraft,
    SetupStep,
    ShowCategories,
)
from bot.language import LANGUAGES
from bot.setup import CURRENCIES, LATER, SEPARATOR, SUMMARY_TIMES, TIME_ZONE_CODES

TELEGRAM_LIMIT_BYTES = 64
DRAFT = uuid.UUID("12345678-1234-4234-8234-123456789abc")
# secrets.token_urlsafe(n) gives ceil(n * 4 / 3) characters.
LONGEST_INVITE = "x" * math.ceil(INVITE_TOKEN_BYTES * 4 / 3)
LONGEST_VERSION = 9999
AN_INVITE = "abc_DEF-1"  # the shape token_urlsafe makes: letters, digits, _ and -


def _longest(words: tuple[str, ...] | list[str]) -> str:
    return max(words, key=lambda word: len(word.encode()))


def _longest_setup_answers() -> str:
    steps = (LANGUAGES, CURRENCIES, SUMMARY_TIMES, TIME_ZONE_CODES)
    longest_each = [_longest(list(choices)) for choices in steps]
    candidates = [SEPARATOR.join(longest_each)]
    candidates += [SEPARATOR.join([LATER, *longest_each[:taken]]) for taken in range(4)]
    return _longest(candidates)


LONGEST: list[CallbackData] = [
    SaveDraft(draft_id=DRAFT),
    PickAmount(draft_id=DRAFT, amount=MAX_ENTRY_RUPIAH),
    EditAmount(draft_id=DRAFT, currency=Currency.JPY),
    ShowCategories(draft_id=DRAFT, direction="spending"),
    PickCategory(draft_id=DRAFT, category=_longest([*INCOME_CATEGORIES, *SPENDING_CATEGORIES])),
    DropDraft(draft_id=DRAFT),
    RenameDraft(draft_id=DRAFT),
    DeleteAnswer(answer="yes"),
    AcceptTerms(answer="yes", version=LONGEST_VERSION),
    AcceptTermsToJoin(answer="yes", version=LONGEST_VERSION, invite_token=LONGEST_INVITE),
    DeclineTerms(answer="no"),
    SetupStep(answers=_longest_setup_answers()),
    RateAnswer(request_id=DRAFT, rating="down"),
    PickPlanTopic(topic=max(PlanTopic, key=lambda topic: len(topic.value))),
]


@pytest.mark.parametrize("button", LONGEST, ids=lambda button: type(button).__name__)
def test_each_button_fits_telegram_s_64_bytes(button: CallbackData) -> None:
    assert len(button.pack().encode()) <= TELEGRAM_LIMIT_BYTES


def test_every_setup_answer_combination_fits() -> None:
    steps = (LANGUAGES, CURRENCIES, SUMMARY_TIMES, TIME_ZONE_CODES)
    for answers in itertools.product(*steps):
        packed = SetupStep(answers=SEPARATOR.join([LATER, *answers])).pack()
        assert len(packed.encode()) <= TELEGRAM_LIMIT_BYTES


OLD_BUTTONS: list[tuple[str, CallbackData]] = [
    (f"save:{DRAFT}", SaveDraft(draft_id=DRAFT)),
    (f"pick:{DRAFT}:150000", PickAmount(draft_id=DRAFT, amount=150000)),
    (f"edit:{DRAFT}:JPY", EditAmount(draft_id=DRAFT, currency=Currency.JPY)),
    (f"edit:{DRAFT}", EditRupiahAmount(draft_id=DRAFT)),
    (f"cats:{DRAFT}:income", ShowCategories(draft_id=DRAFT, direction="income")),
    (f"cat:{DRAFT}:Pemasukan Lain", PickCategory(draft_id=DRAFT, category="Pemasukan Lain")),
    (f"drop:{DRAFT}", DropDraft(draft_id=DRAFT)),
    ("delete:no", DeleteAnswer(answer="no")),
    ("terms:yes:3", AcceptTerms(answer="yes", version=3)),
    (
        f"terms:yes:3:{AN_INVITE}",
        AcceptTermsToJoin(answer="yes", version=3, invite_token=AN_INVITE),
    ),
    ("terms:no", DeclineTerms(answer="no")),
    ("setup:later|ja|JPY", SetupStep(answers="later|ja|JPY")),
]


@pytest.mark.parametrize(("sent", "reads_as"), OLD_BUTTONS, ids=lambda value: str(value)[:12])
def test_a_button_sent_before_still_reads_the_same(sent: str, reads_as: CallbackData) -> None:
    assert type(reads_as).unpack(sent) == reads_as
