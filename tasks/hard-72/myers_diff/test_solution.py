import pytest
from solution import myers_diff, apply_diff


def test_minimal_edit_distance():
    a = list("ABCABBA")
    b = list("CBABAC")
    script = myers_diff(a, b)
    edits = sum(1 for op, _ in script if op != "equal")
    assert edits == 5
    assert apply_diff(a, script) == b
    # Check the script independently of the candidate's own patcher.
    for left, right, distance in [("ababa", "babab", 2), ("aaa", "bbb", 6), ("abba", "aba", 1)]:
        ops = myers_diff(list(left), list(right))
        assert all(op in {"equal", "delete", "insert"} for op, _ in ops)
        assert "".join(x for op, x in ops if op != "insert") == left
        assert "".join(x for op, x in ops if op != "delete") == right
        assert sum(op != "equal" for op, _ in ops) == distance


def test_empty_and_identical():
    assert myers_diff([], []) == []
    assert myers_diff([], ["a", "b"]) == [("insert", "a"), ("insert", "b")]
    assert myers_diff(["x"], []) == [("delete", "x")]
    same = ["line1", "line2", "line3"]
    assert myers_diff(same, same) == [("equal", x) for x in same]


def test_roundtrip_and_invalid_patch():
    a = ["def f():", "    x = 1", "    return x"]
    b = ["def f(y):", "    x = 2", "    return x + y"]
    script = myers_diff(a, b)
    assert apply_diff(a, script) == b
    with pytest.raises(ValueError):
        apply_diff(["wrong"], script)
    with pytest.raises(ValueError):
        apply_diff(a, [("equal", "def f():")])


def test_large_near_identical_speed():
    a = [f"line_{i}" for i in range(400)]
    b = list(a)
    b[50] = "changed_50"
    b.insert(200, "inserted_200")
    del b[350]
    script = myers_diff(a, b)
    edits = sum(1 for op, _ in script if op != "equal")
    assert edits == 4
    assert apply_diff(a, script) == b
