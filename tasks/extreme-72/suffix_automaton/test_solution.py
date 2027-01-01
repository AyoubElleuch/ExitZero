from solution import SuffixAutomaton


def test_distinct_and_occurrences():
    sam = SuffixAutomaton("ababa")
    assert sam.distinct_substrings() == 9
    assert sam.count_occurrences("aba") == 2
    assert sam.count_occurrences("a") == 3
    assert sam.count_occurrences("z") == 0
    for text in ("", "aaaaaa", "abbababb", "mississippi"):
        index = SuffixAutomaton(text)
        assert index.count_occurrences("") == len(text) + 1
        for start in range(len(text)):
            for end in range(start + 1, len(text) + 1):
                pattern = text[start:end]
                expected = sum(text.startswith(pattern, i) for i in range(len(text)))
                assert index.count_occurrences(pattern) == expected


def test_kth_distinct_lexicographical():
    s = "banana"
    sam = SuffixAutomaton(s)
    expected = sorted({s[i:j] for i in range(len(s)) for j in range(i + 1, len(s) + 1)})
    assert sam.distinct_substrings() == len(expected)
    for idx, sub in enumerate(expected, 1):
        assert sam.kth_distinct(idx) == sub
    assert sam.kth_distinct(0) is None
    assert sam.kth_distinct(len(expected) + 1) is None


def test_longest_common_substring():
    sam = SuffixAutomaton("xabxac_hello_world_zz")
    assert sam.longest_common_substring("qqq_hello_world_ppp") == "_hello_world_"
    assert sam.longest_common_substring("12345") == ""


def test_large_string_linear_speed():
    text = ("abacabadabacaba" * 600)
    sam = SuffixAutomaton(text)
    assert sam.count_occurrences("dabacaba") == 600
    assert sam.distinct_substrings() > 10000
