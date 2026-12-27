"""D125: a period's dates end today at the latest, and a week starts on Monday."""

from datetime import date

from ava.ask.plain_periods import Period, period_of_month, period_of_word, period_of_year

TODAY = date(2026, 12, 27)  # a Sunday


def test_this_week_runs_from_monday_to_today() -> None:
    assert period_of_word("this_week", TODAY) == Period(date(2026, 12, 21), TODAY)


def test_last_week_is_monday_to_sunday_before() -> None:
    assert period_of_word("last_week", TODAY) == Period(date(2026, 12, 14), date(2026, 12, 20))


def test_last_month_in_january_is_last_years_december() -> None:
    january = date(2027, 1, 5)
    assert period_of_word("last_month", january) == Period(date(2026, 12, 1), date(2026, 12, 31))


def test_this_year_ends_today() -> None:
    assert period_of_word("this_year", TODAY) == Period(date(2026, 1, 1), TODAY)


def test_a_month_named_alone_is_the_latest_that_has_begun() -> None:
    assert period_of_month(11, None, TODAY) == Period(date(2026, 11, 1), date(2026, 11, 30))
    in_january = date(2027, 1, 5)
    assert period_of_month(12, None, in_january) == Period(date(2026, 12, 1), date(2026, 12, 31))


def test_the_current_month_named_ends_today() -> None:
    assert period_of_month(12, None, TODAY) == Period(date(2026, 12, 1), TODAY)


def test_a_month_or_year_not_begun_is_none() -> None:
    assert period_of_month(1, 2027, TODAY) is None
    assert period_of_year(2027, TODAY) is None


def test_a_month_number_out_of_bounds_is_none() -> None:
    assert period_of_month(13, None, TODAY) is None
    assert period_of_month(0, None, TODAY) is None


def test_a_february_ends_on_its_last_day() -> None:
    assert period_of_month(2, 2024, TODAY) == Period(date(2024, 2, 1), date(2024, 2, 29))
