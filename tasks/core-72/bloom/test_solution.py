import hashlib
import math
import pytest
from solution import BloomFilter


def test_deterministic_positions_no_salted_hash():
    bf = BloomFilter(m=1024, k=3)
    d = hashlib.sha256(b"hello").digest()
    h1 = int.from_bytes(d[0:8], "big")
    h2 = int.from_bytes(d[8:16], "big") | 1
    expected = [(h1 + i * h2) % 1024 for i in range(3)]
    assert bf.positions("hello") == expected


def test_no_false_negatives():
    bf = BloomFilter(m=512, k=4)
    words = [f"item-{i}" for i in range(50)]
    for w in words:
        bf.add(w)
    for w in words:
        assert w in bf


def test_estimated_fpr_monotonic():
    bf = BloomFilter(m=256, k=3)
    f0 = bf.estimated_fpr()
    assert f0 == 0.0
    bf.add("a")
    f1 = bf.estimated_fpr()
    for i in range(20):
        bf.add(f"k-{i}")
    f2 = bf.estimated_fpr()
    assert f0 < f1 < f2 < 1.0
    bf.add("a")  # Repeated calls count even if no new bits are set.
    assert bf.estimated_fpr() == pytest.approx((1 - math.exp(-3 * 22 / 256)) ** 3)


def test_invalid_params_and_empty_filter():
    bf = BloomFilter(m=64, k=2)
    assert ("missing" in bf) is False
    with pytest.raises(ValueError):
        BloomFilter(m=0, k=2)
    with pytest.raises(ValueError):
        BloomFilter(m=64, k=0)
