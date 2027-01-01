import random
import pytest
from solution import compute_delay


def test_exponential_bounds_and_determinism():
    r1 = random.Random(42)
    r2 = random.Random(42)
    d0 = compute_delay(0, base_s=0.5, cap_s=10.0, rng=r1)
    d1 = compute_delay(1, base_s=0.5, cap_s=10.0, rng=r1)
    assert 0.0 <= d0 <= 0.5
    assert 0.0 <= d1 <= 1.0
    assert d0 == compute_delay(0, base_s=0.5, cap_s=10.0, rng=r2)
    assert d1 == compute_delay(1, base_s=0.5, cap_s=10.0, rng=r2)
    oracle = random.Random(42)
    assert [d0, d1] == [oracle.uniform(0, 0.5), oracle.uniform(0, 1)]


def test_cap_clamp_on_large_attempt():
    rng = random.Random(7)
    for _ in range(20):
        d = compute_delay(10, base_s=1.0, cap_s=5.0, rng=rng)
        assert 0.0 <= d <= 5.0


def test_retry_after_override_and_cap():
    rng = random.Random(1)
    assert compute_delay(0, base_s=0.5, cap_s=10.0, rng=rng, retry_after_s=3.5) == 3.5
    assert compute_delay(0, base_s=0.5, cap_s=10.0, rng=rng, retry_after_s=25.0) == 10.0
    assert compute_delay(0, base_s=0.5, cap_s=10.0, rng=rng, retry_after_s=0.0) == 0.0
    assert rng.getstate() == random.Random(1).getstate()


def test_invalid_inputs_raise():
    rng = random.Random(0)
    with pytest.raises(ValueError):
        compute_delay(-1, 1.0, 5.0, rng)
    with pytest.raises(ValueError):
        compute_delay(0, 0.0, 5.0, rng)
    with pytest.raises(ValueError):
        compute_delay(0, 1.0, 0.0, rng)
    with pytest.raises(ValueError):
        compute_delay(0, 1.0, 5.0, rng, retry_after_s=-0.1)
