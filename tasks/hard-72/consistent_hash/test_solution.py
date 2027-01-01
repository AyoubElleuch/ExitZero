from collections import Counter
import pytest
from solution import HashRing


def test_distinct_replicas_and_wrap():
    r = HashRing(vnodes=50)
    for n in ["n1", "n2", "n3"]:
        r.add_node(n)
    got = r.get_nodes("user:42", count=3)
    assert len(got) == 3 and len(set(got)) == 3
    assert len(r.get_nodes("user:42", count=10)) == 3


def test_minimal_disruption_on_add():
    r = HashRing(vnodes=120)
    for n in ["a", "b", "c", "d"]:
        r.add_node(n)
    before = {f"k{i}": r.get_nodes(f"k{i}", 1)[0] for i in range(1000)}
    r.add_node("e")
    moved = sum(1 for i in range(1000) if r.get_nodes(f"k{i}", 1)[0] != before[f"k{i}"])
    # Ideally ~20% (200 keys); allow generous 10%..35% band
    assert 100 <= moved <= 350
    assert all(r.get_nodes(k, 1)[0] in {owner, "e"} for k, owner in before.items())
    r.remove_node("e")
    assert all(r.get_nodes(k, 1) == [owner] for k, owner in before.items())


def test_weighted_distribution():
    r = HashRing(vnodes=120)
    r.add_node("small", weight=1)
    r.add_node("big", weight=3)
    counts = Counter(r.get_nodes(f"item-{i}", 1)[0] for i in range(2000))
    ratio = counts["big"] / max(1, counts["small"])
    assert 2.2 <= ratio <= 3.9


def test_remove_and_edge_cases():
    r = HashRing(vnodes=20)
    assert r.get_nodes("k", 2) == []
    with pytest.raises(ValueError):
        r.add_node("x", weight=0)
    r.add_node("x")
    r.remove_node("x")
    assert r.get_nodes("k", 1) == []
