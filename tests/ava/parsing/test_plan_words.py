"""What counts as a plan's code or the word for the plan (D134)."""

import pytest

from ava.parsing.plan_questions import PlanMessage, PlanQuestion, PlanTopic, read_plan_message
from ava.parsing.plan_words import RENEW_WORDS, is_plan_word, read_bare_code, read_plan_code
from ava.parsing.typed_words import WordLanguage


@pytest.mark.parametrize(
    "typed",
    ["PAKET 48213", "paket 48213", "Paket48213", " paket  482 13. ", "plan 48213", "プラン48213"],
)
def test_a_code_is_read_in_any_case_and_spacing(typed: str) -> None:
    assert read_plan_code(typed) == "48213"


@pytest.mark.parametrize("typed", ["paket 15000", "paket 48210", "paket 08213", "paket 05001"])
def test_a_price_or_a_leading_zero_is_never_a_code(typed: str) -> None:
    assert read_plan_code(typed) is None


@pytest.mark.parametrize(
    "typed", ["paket", "paket 4821", "paket 482131", "beli paket 48213", "paket 48213 rb", "48213"]
)
def test_anything_more_or_less_than_the_word_and_five_digits_is_no_code(typed: str) -> None:
    assert read_plan_code(typed) is None


def test_five_digits_alone_may_be_a_code_unless_they_end_in_zero() -> None:
    assert (read_bare_code("48213"), read_bare_code("48210")) == ("48213", None)


@pytest.mark.parametrize("typed", ["paket", "Paket?", "PLAN", "my plan", "プラン？"])
def test_the_word_alone_asks_about_the_plan(typed: str) -> None:
    assert is_plan_word(typed)


@pytest.mark.parametrize("typed", ["paket 48rb", "paket shopee", "paket liburan 2jt"])
def test_a_parcel_is_not_the_plan(typed: str) -> None:
    assert not is_plan_word(typed)


@pytest.mark.parametrize("language", list(RENEW_WORDS))
def test_the_renew_word_people_are_told_to_send_is_read_as_renewing(language: WordLanguage) -> None:
    asked = read_plan_message(RENEW_WORDS[language])
    assert asked == PlanMessage((PlanQuestion(PlanTopic.RENEW, None),))
