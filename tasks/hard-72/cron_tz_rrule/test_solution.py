from datetime import datetime
import pytest
from solution import expand_rrule


def test_daily_and_weekly_byday():
    start = datetime(2025, 1, 1, 9, 30)  # Wednesday
    res = expand_rrule("FREQ=WEEKLY;INTERVAL=1;BYDAY=MO,WE,FR;COUNT=5", start)
    assert res == [
        datetime(2025, 1, 1, 9, 30),
        datetime(2025, 1, 3, 9, 30),
        datetime(2025, 1, 6, 9, 30),
        datetime(2025, 1, 8, 9, 30),
        datetime(2025, 1, 10, 9, 30),
    ]


def test_monthly_ordinal_byday_and_neg_day():
    start = datetime(2025, 1, 1, 12, 0)
    # Last Friday of each month
    fris = expand_rrule("RRULE:FREQ=MONTHLY;BYDAY=-1FR;COUNT=3", start)
    assert fris == [
        datetime(2025, 1, 31, 12, 0),
        datetime(2025, 2, 28, 12, 0),
        datetime(2025, 3, 28, 12, 0),
    ]
    # Day 31 skips February
    d31 = expand_rrule("FREQ=MONTHLY;BYMONTHDAY=31;COUNT=3", start)
    assert d31 == [
        datetime(2025, 1, 31, 12, 0),
        datetime(2025, 3, 31, 12, 0),
        datetime(2025, 5, 31, 12, 0),
    ]
    last = expand_rrule("FREQ=MONTHLY;BYMONTHDAY=-1;COUNT=5", datetime(2024, 1, 31, 8), limit=3)
    assert list(last) == [datetime(2024, m, d, 8) for m, d in [(1, 31), (2, 29), (3, 31)]]


def test_yearly_leap_and_until():
    start = datetime(2024, 2, 29, 8, 0)
    leaps = expand_rrule("FREQ=YEARLY;COUNT=3", start)
    assert leaps == [
        datetime(2024, 2, 29, 8, 0),
        datetime(2028, 2, 29, 8, 0),
        datetime(2032, 2, 29, 8, 0),
    ]
    bounded = expand_rrule("FREQ=DAILY;INTERVAL=2;UNTIL=20250105T090000", datetime(2025, 1, 1, 9, 0))
    assert len(bounded) == 3
    assert bounded[-1] == datetime(2025, 1, 5, 9, 0)


def test_validation_errors():
    for bad in ["FREQ=HOURLY", "INTERVAL=2", "FREQ=DAILY;INTERVAL=0", "FREQ=WEEKLY;BYDAY=XX"]:
        with pytest.raises(ValueError):
            expand_rrule(bad, datetime(2025, 1, 1))
