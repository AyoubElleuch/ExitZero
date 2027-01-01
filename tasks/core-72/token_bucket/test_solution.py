import pytest
from solution import TokenBucket


def test_basic_burst_and_refill():
    tb = TokenBucket(rate=2.0, capacity=3.0, start_time=10.0)
    assert tb.allow(1.0, now=10.0) is True
    assert tb.allow(2.0, now=10.0) is True
    assert tb.allow(1.0, now=10.0) is False
    assert tb.allow(1.0, now=10.5) is True
    assert tb.allow(1.0, now=10.5) is False


def test_fractional_accumulation():
    tb = TokenBucket(rate=0.5, capacity=2.0, start_time=0.0)
    assert tb.allow(2.0, now=0.0) is True
    assert tb.allow(1.0, now=1.0) is False
    assert abs(tb.available(now=1.0) - 0.5) < 1e-9
    assert tb.allow(1.0, now=2.0) is True
    assert tb.allow(0.0, now=3.0) is True
    assert tb.allow(0.5 + 5e-13, now=3.0) is True
    assert tb.available(now=3.0) == 0.0


def test_capacity_ceiling():
    tb = TokenBucket(rate=10.0, capacity=5.0, start_time=0.0)
    assert tb.allow(5.0, now=0.0) is True
    assert abs(tb.available(now=100.0) - 5.0) < 1e-9
    assert tb.allow(5.0, now=100.0) is True
    assert tb.allow(0.1, now=100.0) is False


def test_time_regression_safety():
    tb = TokenBucket(rate=1.0, capacity=2.0, start_time=10.0)
    assert tb.allow(2.0, now=10.0) is True
    assert tb.allow(1.0, now=11.0) is True
    assert tb.allow(1.0, now=5.0) is False
    assert abs(tb.available(now=11.5) - 0.5) < 1e-9
    with pytest.raises(ValueError):
        TokenBucket(rate=0.0, capacity=1.0)
    with pytest.raises(ValueError):
        tb.allow(-1.0, now=12.0)
