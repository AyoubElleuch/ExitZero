from solution import merge3


def test_non_overlapping_clean_merge():
    base = ["a", "b", "c", "d", "e"]
    ours = ["A", "b", "c", "d", "e"]
    theirs = ["a", "b", "c", "d", "E"]
    clean, res = merge3(base, ours, theirs)
    assert clean is True
    assert res == ["A", "b", "c", "d", "E"]


def test_identical_changes_converge():
    base = ["a", "b", "c"]
    ours = ["a", "B_NEW", "c"]
    theirs = ["a", "B_NEW", "c"]
    clean, res = merge3(base, ours, theirs)
    assert clean is True
    assert res == ["a", "B_NEW", "c"]


def test_true_conflict_markers():
    base = ["header", "x = 1", "footer"]
    ours = ["header", "x = 2", "footer"]
    theirs = ["header", "x = 3", "footer"]
    clean, res = merge3(base, ours, theirs)
    assert clean is False
    assert res == [
        "header",
        "<<<<<<< ours",
        "x = 2",
        "=======",
        "x = 3",
        ">>>>>>> theirs",
        "footer",
    ]
    # Two separate conflict regions must preserve the unchanged middle.
    clean, lines = merge3(["a", "mid", "b"], ["A", "mid", "B"], ["x", "mid", "y"])
    assert not clean
    assert lines == [
        "<<<<<<< ours", "A", "=======", "x", ">>>>>>> theirs",
        "mid",
        "<<<<<<< ours", "B", "=======", "y", ">>>>>>> theirs",
    ]


def test_insertions_and_deletions_merge():
    base = ["1", "2", "3", "4"]
    ours = ["0", "1", "2", "3", "4"]
    theirs = ["1", "2", "4"]
    clean, res = merge3(base, ours, theirs)
    assert clean is True
    assert res == ["0", "1", "2", "4"]
