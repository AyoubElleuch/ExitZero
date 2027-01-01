import pytest
from solution import topo_sort


def test_lexicographic_tie_breaking():
    assert topo_sort(["c", "a", "b"], [("c", "b")]) == ["a", "c", "b"]
    assert topo_sort(["d", "b", "c", "a"], [("d", "a"), ("b", "a")]) == ["b", "c", "d", "a"]


def test_duplicate_edges_and_isolated_nodes():
    assert topo_sort(["z", "a", "m"], [("a", "m"), ("a", "m"), ("a", "m")]) == ["a", "m", "z"]


def test_cycle_and_self_loop_raise():
    with pytest.raises(ValueError):
        topo_sort(["a", "b"], [("a", "b"), ("b", "a")])
    with pytest.raises(ValueError):
        topo_sort(["a"], [("a", "a")])
    # A valid component cannot mask a disconnected cycle.
    with pytest.raises(ValueError):
        topo_sort(["a", "a"], [("a", "b"), ("x", "y"), ("y", "x")])


def test_empty_and_implicit_edge_nodes():
    assert topo_sort([], []) == []
    assert topo_sort(["c"], [("b", "a")]) == ["b", "a", "c"]
