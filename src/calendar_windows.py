"""Date-window helpers shared by the SQL parameters and the tests.

Conventions (decision D-021):

- A "12-month" window means 12 calendar months ending on a month-end
  snapshot date. For the 2021-10-31 snapshot that is 2020-11-01 to 2021-10-31.
- Outcome windows are the calendar months that follow the snapshot. For the
  2021-10-31 snapshot the 12-month outcome window is 2021-11-01 to 2022-10-31.
- Fixed horizons (30, 60, 90, 180, 365 days) count exact days after the index date.
- February 29 is an ordinary day. A calendar window that contains it is one day
  longer; an exact-day horizon that crosses it ends one calendar day earlier.

All windows are inclusive at both ends.
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta


def is_month_end(day: date) -> bool:
    """True if the date is the last day of its month."""
    return day.day == calendar.monthrange(day.year, day.month)[1]


def add_months(first_of_month: date, months: int) -> date:
    """Shift a first-of-month date by a whole number of months."""
    if first_of_month.day != 1:
        raise ValueError(f"expected a first-of-month date, got {first_of_month}")
    index = first_of_month.year * 12 + (first_of_month.month - 1) + months
    return date(index // 12, index % 12 + 1, 1)


def _require_month_end(snapshot: date) -> None:
    if not is_month_end(snapshot):
        raise ValueError(f"snapshot dates must be month-ends, got {snapshot}")


def trailing_window(snapshot: date, months: int) -> tuple[date, date]:
    """The `months` calendar months ending on the snapshot date."""
    _require_month_end(snapshot)
    first_after = add_months(snapshot.replace(day=1), 1)
    return add_months(first_after, -months), snapshot


def earlier_window(snapshot: date, recent_months: int, earlier_months: int) -> tuple[date, date]:
    """The `earlier_months` calendar months immediately before the trailing window.

    With recent_months=12 and earlier_months=10 this is the extra history that
    turns a 12-month feature window into the 22-month extended window.
    """
    recent_start, _ = trailing_window(snapshot, recent_months)
    return add_months(recent_start, -earlier_months), recent_start - timedelta(days=1)


def following_window(snapshot: date, months: int) -> tuple[date, date]:
    """The `months` calendar months starting the day after the snapshot."""
    _require_month_end(snapshot)
    start = snapshot + timedelta(days=1)
    return start, add_months(start, months) - timedelta(days=1)


def exact_day_horizon(index_date: date, days: int) -> tuple[date, date]:
    """The `days` days after the index date (the index date itself excluded)."""
    return index_date + timedelta(days=1), index_date + timedelta(days=days)


def window_is_observed(window_start: date, data_start: date) -> bool:
    """True if a window starts on or after the first date of available data."""
    return window_start >= data_start


def months_spanned(start: date, end: date) -> int:
    """Number of calendar months touched by an inclusive date range."""
    return (end.year - start.year) * 12 + (end.month - start.month) + 1
