import pytest
from solution import merge_intervals, subtract_intervals


def test_merge_touch_true_and_false():
    assert merge_intervals([(1, 2), (2, 3)], touch=True) == [(1, 3)]
    assert merge_intervals([(1, 2), (2, 3)], touch=False) == [(1, 2), (2, 3)]
    assert merge_intervals([(1, 4), (3, 6)], touch=False) == [(1, 6)]


def test_unsorted_nested_and_points():
    assert merge_intervals([(5, 8), (1, 10), (2, 3)], touch=True) == [(1, 10)]
    assert merge_intervals([(2, 2), (1, 3)], touch=False) == [(1, 3)]
    assert merge_intervals([(1, 2), (2, 2)], touch=False) == [(1, 2), (2, 2)]


def test_subtract_splits_and_trims():
    assert subtract_intervals([(0, 10)], [(2, 4), (6, 8)]) == [(0, 2), (4, 6), (8, 10)]
    assert subtract_intervals([(0, 5), (6, 10)], [(3, 7)]) == [(0, 3), (7, 10)]
    assert subtract_intervals([(1, 5)], [(0, 6)]) == []
    # Both inputs need normalizing before the cuts are applied.
    assert subtract_intervals(
        [(8, 12), (0, 5), (4, 8)], [(7, 10), (2, 5), (4, 6), (-3, 1)]
    ) == [(1, 2), (6, 7), (10, 12)]


def test_empty_and_invalid_intervals():
    assert merge_intervals([]) == []
    assert subtract_intervals([], [(1, 2)]) == []
    with pytest.raises(ValueError):
        merge_intervals([(5, 2)])
    with pytest.raises(ValueError):
        subtract_intervals([(1, 5)], [(4, 2)])
