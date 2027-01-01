import random
import pytest
from solution import IntervalTree


def test_insert_overlap_and_stab():
    t = IntervalTree()
    t.insert(10, 20, "a")
    t.insert(15, 30, "b")
    t.insert(25, 35, "c")
    assert t.stab(17) == [(10, 20, "a"), (15, 30, "b")]
    assert t.overlap(21, 24) == [(15, 30, "b")]
    assert t.stab(5) == []


def test_delete_updates_max_hi():
    t = IntervalTree()
    t.insert(1, 100, "huge")
    t.insert(5, 10, "small")
    assert t.delete(1, 100, "huge") is True
    assert t.delete(1, 100, "huge") is False
    assert t.stab(50) == []
    assert t.stab(7) == [(5, 10, "small")]


def test_duplicates_and_validation():
    t = IntervalTree()
    with pytest.raises(ValueError):
        t.insert(10, 5, "bad")
    t.insert(1, 5, "dup")
    t.insert(1, 5, "dup")
    assert len(t.stab(3)) == 2
    assert t.delete(1, 5, "dup") is True
    assert len(t.stab(3)) == 1
    tree = IntervalTree()
    for label in ("z", "b", "b", "a"):
        tree.insert(-5, 0, label)
    assert tree.delete(-5, 0, "b")
    assert tree.stab(0) == [(-5, 0, label) for label in ("a", "b", "z")]
    assert not tree.delete(-5, 0, "other")


def test_stress_against_bruteforce():
    rng = random.Random(7)
    t = IntervalTree()
    ref: list[tuple[int, int, str]] = []
    for i in range(250):
        lo = rng.randint(0, 100)
        hi = lo + rng.randint(0, 30)
        lbl = f"n{i}"
        t.insert(lo, hi, lbl)
        ref.append((lo, hi, lbl))
    for _ in range(80):
        idx = rng.randrange(len(ref))
        item = ref.pop(idx)
        assert t.delete(*item) is True
    for _ in range(30):
        a = rng.randint(0, 110)
        b = a + rng.randint(0, 20)
        expected = sorted(x for x in ref if x[0] <= b and a <= x[1])
        assert t.overlap(a, b) == expected
