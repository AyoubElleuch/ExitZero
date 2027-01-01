from datetime import datetime, timedelta, timezone
import pytest
from solution import next_fire


def test_every_n_minutes_and_strictly_after():
    # Exact match at 10:15:00 must advance to 10:30:00 (strictly after)
    assert next_fire("*/15 * * * *", datetime(2026, 5, 1, 10, 15, 0)) == datetime(2026, 5, 1, 10, 30)
    # 10:15:30 -> next whole minute is 10:16, next match is 10:30
    assert next_fire("*/15 * * * *", datetime(2026, 5, 1, 10, 15, 30)) == datetime(2026, 5, 1, 10, 30)
    assert next_fire("5,20-22 9 * * *", datetime(2026, 5, 1, 9, 20, 0)) == datetime(2026, 5, 1, 9, 21)
    zone = timezone(timedelta(hours=5, minutes=30))
    start = datetime(2026, 5, 1, 9, 11, 59, 999999, tzinfo=zone)
    result = next_fire("2-20/5 9 * * *", start)
    assert result == datetime(2026, 5, 1, 9, 12, tzinfo=zone)
    assert result.tzinfo == zone


def test_dom_dow_or_semantics():
    # 2026-05-01 is Friday (cron dow=5). 2026-05-03 is Sunday (cron dow=0).
    # Both dom=15 and dow=0 (Sunday) restricted -> OR rule hits Sunday May 3 before May 15!
    assert next_fire("0 8 15 * 0", datetime(2026, 5, 1, 9, 0)) == datetime(2026, 5, 3, 8, 0)
    # When dom is '*', only dow=0 applies -> still May 3
    assert next_fire("0 8 * * 0", datetime(2026, 5, 1, 9, 0)) == datetime(2026, 5, 3, 8, 0)


def test_month_year_rollover_and_leap_day():
    assert next_fire("30 23 31 12 *", datetime(2026, 12, 31, 23, 30)) == datetime(2027, 12, 31, 23, 30)
    assert next_fire("0 0 29 2 *", datetime(2026, 3, 1, 0, 0)) == datetime(2028, 2, 29, 0, 0)


def test_invalid_expressions_raise():
    for bad in ["* * * *", "60 * * * *", "* 24 * * *", "* * 0 * *", "*/0 * * * *", "5-2 * * * *", "0 0 31 2 *"]:
        with pytest.raises(ValueError):
            next_fire(bad, datetime(2026, 1, 1, 0, 0))
