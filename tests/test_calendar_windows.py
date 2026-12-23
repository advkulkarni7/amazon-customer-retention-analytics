"""Window boundaries, recency boundaries and leap-year handling (decision D-021)."""

from datetime import date

import pytest

from src.calendar_windows import (
    add_months,
    earlier_window,
    exact_day_horizon,
    following_window,
    is_month_end,
    months_spanned,
    trailing_window,
    window_is_observed,
)

DATA_START = date(2018, 1, 1)


def test_trailing_twelve_month_window_for_2021_snapshot():
    assert trailing_window(date(2021, 10, 31), 12) == (date(2020, 11, 1), date(2021, 10, 31))


def test_extended_history_is_the_ten_months_before_the_twelve_month_window():
    assert earlier_window(date(2021, 10, 31), 12, 10) == (date(2020, 1, 1), date(2020, 10, 31))


def test_outcome_window_for_2021_snapshot_ends_on_the_last_analysis_day():
    assert following_window(date(2021, 10, 31), 12) == (date(2021, 11, 1), date(2022, 10, 31))


def test_october_2019_extended_history_starts_on_the_first_data_day():
    start, _ = earlier_window(date(2019, 10, 31), 12, 10)
    assert start == DATA_START
    assert window_is_observed(start, DATA_START)


def test_september_2019_extended_history_is_not_observed():
    # Decision D-005: the September 2019 snapshot would need December 2017.
    start, _ = earlier_window(date(2019, 9, 30), 12, 10)
    assert start == date(2017, 12, 1)
    assert not window_is_observed(start, DATA_START)


def test_twelve_calendar_months_containing_february_29_have_366_days():
    start, end = following_window(date(2019, 10, 31), 12)
    assert (start, end) == (date(2019, 11, 1), date(2020, 10, 31))
    assert (end - start).days + 1 == 366


def test_exact_365_day_horizon_across_a_leap_year_ends_a_day_earlier():
    assert exact_day_horizon(date(2019, 10, 31), 365) == (date(2019, 11, 1), date(2020, 10, 30))
    assert exact_day_horizon(date(2021, 10, 31), 365) == (date(2021, 11, 1), date(2022, 10, 31))


def test_recency_boundary_dates_used_in_fixtures():
    snapshot = date(2021, 10, 31)
    assert (snapshot - date(2021, 8, 2)).days == 90
    assert (snapshot - date(2021, 8, 3)).days == 89


def test_month_end_detection_including_leap_february():
    assert is_month_end(date(2020, 2, 29))
    assert not is_month_end(date(2019, 2, 27))
    assert is_month_end(date(2019, 2, 28))


def test_non_month_end_snapshot_is_rejected():
    with pytest.raises(ValueError):
        trailing_window(date(2021, 10, 30), 12)


def test_add_months_crosses_year_boundaries():
    assert add_months(date(2021, 11, 1), 2) == date(2022, 1, 1)
    assert add_months(date(2021, 1, 1), -1) == date(2020, 12, 1)
    with pytest.raises(ValueError):
        add_months(date(2021, 1, 15), 1)


def test_analysis_window_spans_58_months():
    assert months_spanned(date(2018, 1, 1), date(2022, 10, 31)) == 58
