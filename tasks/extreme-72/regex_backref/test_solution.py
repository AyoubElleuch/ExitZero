from solution import rx_match


def test_capturing_and_backreferences():
    assert rx_match(r"<(\w+)>.*</\1>", "<div>hello</div>") == ["<div>hello</div>", "div"]
    assert rx_match(r"<(\w+)>.*</\1>", "<div>hello</span>") is None
    assert rx_match(r"(\w+)-\1-\1", "ha-ha-ha") == ["ha-ha-ha", "ha"]
    # Backtrack from a shorter alternative or lazy capture to finish the match.
    assert rx_match(r"(a|ab)c\1", "abcab") == ["abcab", "ab"]
    assert rx_match(r"(a+?)b\1", "aaabaaa") == ["aaabaaa", "aaa"]
    assert rx_match(r"(a+?)b\1", "aaabaa") is None


def test_lazy_vs_greedy_quantifiers():
    assert rx_match(r"(a+?)(a+)", "aaaa") == ["aaaa", "a", "aaa"]
    assert rx_match(r"(a+)(a+)", "aaaa") == ["aaaa", "aaa", "a"]


def test_lookahead_pos_and_neg():
    assert rx_match(r"(?=.*\d)(?=.*a)\w+", "abc123") == ["abc123"]
    assert rx_match(r"(?=.*\d)(?=.*a)\w+", "abcdef") is None
    assert rx_match(r"(?!foo)\w+", "bar") == ["bar"]
    assert rx_match(r"(?!foo)\w+", "foobar") is None


def test_non_capturing_and_unmatched_groups():
    assert rx_match(r"(?:ab)+(\d+)", "abab42") == ["abab42", "42"]
    assert rx_match(r"(a)|(b)", "b") == ["b", None, "b"]
