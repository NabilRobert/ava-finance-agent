"""The personal help page's part on plans (src/ava/ask/help/personal.md, D147), which the
model reads for a plan question code didn't read: the plan and its free month, what happens
unpaid (D160), where to see yours in each channel, money back within D146's working days,
and how to tell plans haven't started, as the page is read before they start too."""

from ava.ask.help_pages import help_page
from ava.parsing.plan_words import PLAN_WORDS
from ava.plans.catalog import MONEY_BACK_WORKING_DAYS
from ava.plans.unpaid import FROZEN_FOR, GRACE_DAYS

PLANS_HEADING = "## Plans"


def _plans_part() -> str:
    page = help_page("personal")
    assert PLANS_HEADING in page
    return page.split(PLANS_HEADING, 1)[1].split("\n## ", 1)[0]


def test_the_plans_part_says_the_first_month_is_free_and_no_plan_is() -> None:
    part = _plans_part()
    assert "Pribadi" in part
    assert "Gratis" not in part
    assert "there is no free plan after it" in " ".join(part.split())


def test_the_plans_part_gives_the_days_until_an_unpaid_account_is_frozen_and_deleted() -> None:
    part = _plans_part()
    assert f"{GRACE_DAYS} extra days" in part
    assert f"{FROZEN_FOR.days} days after it was frozen" in part


def test_the_plans_part_says_where_to_see_a_plan_on_the_web_and_in_the_chats() -> None:
    part = _plans_part()
    assert "Plan (Paket) in the web app's menu" in part
    for language in ("id", "en"):
        assert f'"{PLAN_WORDS[language][0]}"' in part


def test_the_plans_part_gives_the_days_money_takes_to_come_back() -> None:
    assert f"within {MONEY_BACK_WORKING_DAYS} working days" in _plans_part()


def test_the_plans_part_says_how_to_tell_plans_have_not_started() -> None:
    assert "plans haven't started yet" in _plans_part()
