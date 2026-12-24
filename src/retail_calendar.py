"""Retail calendar (amendment A11, decision D-026; spec Section 15).

Rule-based dates are computed here and tested against a reference list
(tests/test_retail_calendar.py): Easter (Gregorian computus), Mother's Day
(second Sunday of May), Father's Day (third Sunday of June), Thanksgiving
(fourth Thursday of November), Black Friday (the day after) and Cyber Monday
(the Monday after). Fixed dates and the back-to-school window come from
config.yaml; promotional events (Prime Day, Prime Early Access) are verified
dates from config.yaml. These flags explain monthly patterns only: they are
never model features or the basis for attributing demand to an event.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any


def easter(year: int) -> date:
    """Western (Gregorian) Easter Sunday: the anonymous Gregorian algorithm."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The n-th given weekday (Monday = 0) of a month."""
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def thanksgiving(year: int) -> date:
    return nth_weekday(year, 11, 3, 4)


def rule_based_dates(year: int) -> dict[str, date]:
    t = thanksgiving(year)
    return {
        "easter": easter(year),
        "mothers_day": nth_weekday(year, 5, 6, 2),
        "fathers_day": nth_weekday(year, 6, 6, 3),
        "thanksgiving": t,
        "black_friday": t + timedelta(days=1),
        "cyber_monday": t + timedelta(days=4),
    }


def calendar_rows(cfg: dict[str, Any], years: list[int]) -> list[tuple[date, str, str]]:
    """(date, event, event group) for every flagged day in the given years."""
    cal = cfg["retail_calendar"]
    rows: list[tuple[date, str, str]] = []
    for year in years:
        for event, mmdd in cal["fixed_dates"].items():
            month, day = (int(x) for x in mmdd.split("-"))
            rows.append((date(year, month, day), event, "fixed holiday"))
        for event, day in rule_based_dates(year).items():
            if event in cal["rule_based"]:
                rows.append((day, event, "rule-based holiday"))
        t = rule_based_dates(year)
        day = t["black_friday"]
        while day <= t["cyber_monday"]:
            rows.append((day, "black_friday_to_cyber_monday", "promotion window"))
            day += timedelta(days=1)
        start = date(year, *(int(x) for x in cal["back_to_school_window"]["start"].split("-")))
        end = date(year, *(int(x) for x in cal["back_to_school_window"]["end"].split("-")))
        day = start
        while day <= end:
            rows.append((day, "back_to_school_window", "labeled window convention"))
            day += timedelta(days=1)
    for event in cal.get("promotional_events") or []:
        day = event["start"]
        while day <= event["end"]:
            if day.year in years:
                rows.append((day, event["event"].lower().replace(" ", "_"), "verified promotion"))
            day += timedelta(days=1)
    return sorted(set(rows))
