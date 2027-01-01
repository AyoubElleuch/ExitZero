import random
import pytest
from solution import BPlusTree


def test_insert_split_and_lookup():
    with pytest.raises(ValueError):
        BPlusTree(order=2)
    t = BPlusTree(order=3)
    for k in range(50, 0, -1):
        t.put(k, f"v{k}")
    assert len(t) == 50
    for k in range(1, 51):
        assert t.get(k) == f"v{k}"
    assert t.get(999) is None


def test_overwrite_and_range_query():
    t = BPlusTree(order=4)
    for k in range(0, 100, 2):
        t.put(k, k * 10)
    t.put(10, -1)
    assert len(t) == 50
    assert t.get(10) == -1
    assert t.range_query(6, 14) == [(6, 60), (8, 80), (10, -1), (12, 120), (14, 140)]
    assert t.range_query(20, 10) == []


def test_delete_rebalance_and_collapse():
    t = BPlusTree(order=3)
    for k in range(1, 41):
        t.put(k, k)
    for k in range(1, 41, 2):
        assert t.delete(k) is True
    assert t.delete(1) is False
    assert len(t) == 20
    assert t.range_query(1, 40) == [(k, k) for k in range(2, 41, 2)]
    for k in range(2, 41, 2):
        assert t.delete(k) is True
    assert len(t) == 0
    assert t.range_query(0, 100) == []
    # Split a collapsed tree again, then remove separators across several leaves.
    for k in range(63, -1, -1):
        t.put(k, -k)
    for k in range(0, 64, 2):
        assert t.delete(k)
    assert len(t) == 32
    assert t.range_query(11, 49) == [(k, -k) for k in range(11, 50, 2)]


def test_randomized_stress_against_dict():
    rng = random.Random(42)
    t = BPlusTree(order=4)
    ref = {}
    for _ in range(400):
        op = rng.random()
        k = rng.randint(0, 80)
        if op < 0.65:
            v = rng.randint(0, 10000)
            t.put(k, v)
            ref[k] = v
        else:
            assert t.delete(k) == (k in ref)
            ref.pop(k, None)
    assert len(t) == len(ref)
    assert t.range_query(0, 80) == sorted(ref.items())
