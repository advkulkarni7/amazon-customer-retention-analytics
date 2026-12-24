"""Retail calendar: rule-based dates against a reference list, and the verified
promotional dates against the specification (Section 15)."""

from datetime import date

from src.config import load_config
from src.retail_calendar import calendar_rows, easter, rule_based_dates

# Reference list (published calendars) for the analysis years.
REFERENCE = {
    2018: {"easter": date(2018, 4, 1), "mothers_day": date(2018, 5, 13), "fathers_day": date(2018, 6, 17),
           "thanksgiving": date(2018, 11, 22), "black_friday": date(2018, 11, 23), "cyber_monday": date(2018, 11, 26)},
    2019: {"easter": date(2019, 4, 21), "mothers_day": date(2019, 5, 12), "fathers_day": date(2019, 6, 16),
           "thanksgiving": date(2019, 11, 28), "black_friday": date(2019, 11, 29), "cyber_monday": date(2019, 12, 2)},
    2020: {"easter": date(2020, 4, 12), "mothers_day": date(2020, 5, 10), "fathers_day": date(2020, 6, 21),
           "thanksgiving": date(2020, 11, 26), "black_friday": date(2020, 11, 27), "cyber_monday": date(2020, 11, 30)},
    2021: {"easter": date(2021, 4, 4), "mothers_day": date(2021, 5, 9), "fathers_day": date(2021, 6, 20),
           "thanksgiving": date(2021, 11, 25), "black_friday": date(2021, 11, 26), "cyber_monday": date(2021, 11, 29)},
    2022: {"easter": date(2022, 4, 17), "mothers_day": date(2022, 5, 8), "fathers_day": date(2022, 6, 19),
           "thanksgiving": date(2022, 11, 24), "black_friday": date(2022, 11, 25), "cyber_monday": date(2022, 11, 28)},
}


def test_rule_based_dates_match_the_reference_list():
    for year, expected in REFERENCE.items():
        assert rule_based_dates(year) == expected, year


def test_easter_on_known_years_outside_the_window():
    assert easter(2000) == date(2000, 4, 23)
    assert easter(2024) == date(2024, 3, 31)
    assert easter(2038) == date(2038, 4, 25)   # the latest possible date


def test_easter_always_in_april_in_the_analysis_years():
    # Implementation plan, Section 6: Easter never moves between months in 2018-2022.
    assert all(easter(y).month == 4 for y in range(2018, 2023))


def test_promotional_dates_match_the_specification():
    events = {(e["event"], e["start"], e["end"]) for e in load_config()["retail_calendar"]["promotional_events"]}
    assert events == {
        ("Prime Day", date(2018, 7, 16), date(2018, 7, 17)),
        ("Prime Day", date(2019, 7, 15), date(2019, 7, 16)),
        ("Prime Day", date(2020, 10, 13), date(2020, 10, 14)),
        ("Prime Day", date(2021, 6, 21), date(2021, 6, 22)),
        ("Prime Day", date(2022, 7, 12), date(2022, 7, 13)),
        ("Prime Early Access Sale", date(2022, 10, 11), date(2022, 10, 12)),
    }
    assert load_config()["retail_calendar"]["promotional_events_verified"] is True


def test_back_to_school_window_starts_after_prime_day():
    rows = calendar_rows(load_config(), [2018, 2019])
    bts = sorted(d for d, e, _ in rows if e == "back_to_school_window")
    prime = sorted(d for d, e, _ in rows if e == "prime_day")
    assert bts[0] == date(2018, 8, 1) and bts[-1] == date(2019, 9, 15)
    assert all(p < date(p.year, 8, 1) for p in prime)
    assert not set(bts) & set(prime)
