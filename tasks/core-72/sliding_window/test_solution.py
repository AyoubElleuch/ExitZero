import pytest
from solution import SlidingWindowLimiter


def test_basic_limit_enforcement():
    lim = SlidingWindowLimiter(limit=2, window_s=10.0)
    assert lim.allow("u1", 1.0) is True
    assert lim.allow("u1", 2.0) is True
    assert lim.allow("u1", 3.0) is False
    assert lim.count("u1", 3.0) == 2


def test_exact_boundary_expiry():
    lim = SlidingWindowLimiter(limit=2, window_s=10.0)
    assert lim.allow("u1", 0.0) is True
    assert lim.allow("u1", 5.0) is True
    assert lim.allow("u1", 9.999) is False
    # At now=10.0, ts=0.0 satisfies ts <= 10.0 - 10.0 so it is expired
    assert lim.count("u1", 10.0) == 1
    assert lim.allow("u1", 10.0) is True
    # Two accepted requests at the same instant expire together.
    assert lim.allow("u1", 20.0) is True
    assert lim.allow("u1", 20.0) is True
    assert lim.allow("u1", 20.0) is False
    assert lim.count("u1", 30.0) == 0


def test_per_key_isolation():
    lim = SlidingWindowLimiter(limit=1, window_s=5.0)
    assert lim.allow("a", 1.0) is True
    assert lim.allow("a", 2.0) is False
    assert lim.allow("b", 2.0) is True
    assert lim.count("a", 2.0) == 1
    assert lim.count("b", 2.0) == 1


def test_invalid_config_and_count():
    with pytest.raises(ValueError):
        SlidingWindowLimiter(limit=0, window_s=5.0)
    with pytest.raises(ValueError):
        SlidingWindowLimiter(limit=2, window_s=0.0)
    lim = SlidingWindowLimiter(limit=3, window_s=4.0)
    assert lim.count("missing", 100.0) == 0
