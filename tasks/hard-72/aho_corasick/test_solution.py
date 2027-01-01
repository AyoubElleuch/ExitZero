from solution import AhoCorasick


def test_overlapping_matches():
    ac = AhoCorasick(["he", "she", "his", "hers"])
    assert ac.search("ushers") == [
        (1, 4, "she"),
        (2, 4, "he"),
        (2, 6, "hers"),
    ]


def test_nested_suffix_patterns():
    ac = AhoCorasick(["a", "ab", "bab", "bc", "bca", "c", "caa"])
    got = ac.search("abccab")
    assert (0, 1, "a") in got
    assert (0, 2, "ab") in got
    assert (1, 3, "bc") in got
    assert (2, 3, "c") in got
    assert (3, 4, "c") in got
    assert (4, 5, "a") in got
    assert (4, 6, "ab") in got
    patterns = ["a", "aa", "aaa", "ba", "baa", "aba"]
    matcher = AhoCorasick(patterns)
    for text in ("baaaa", "ababa", "", "aa"):
        expected = sorted((i, i + len(p), p) for i in range(len(text))
                          for p in patterns if text.startswith(p, i))
        assert matcher.search(text) == expected


def test_empty_and_duplicate_patterns():
    ac = AhoCorasick(["", "aba", "aba"])
    assert ac.search("ababa") == [(0, 3, "aba"), (2, 5, "aba")]
    assert AhoCorasick([]).search("hello") == []


def test_large_linear_performance():
    pats = [f"p{i:03d}" for i in range(500)]
    ac = AhoCorasick(pats)
    text = ("x" * 20 + "p042" + "y" * 20 + "p499") * 500
    matches = ac.search(text)
    assert len(matches) == 1000
