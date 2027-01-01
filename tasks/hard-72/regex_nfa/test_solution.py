import pytest
from solution import nfa_fullmatch, nfa_search


def test_operators_and_classes():
    assert nfa_fullmatch(r"(ab|cd)+e?", "abcdab")
    assert nfa_fullmatch(r"(ab|cd)+e?", "cde")
    assert not nfa_fullmatch(r"(ab|cd)+e?", "abce")
    assert nfa_fullmatch(r"[a-z]+_[0-9]?", "abc_")
    assert not nfa_fullmatch(r"[a-z]+_[0-9]?", "abc_00")
    assert nfa_fullmatch(r"[a-z]+_[0-9]+", "hello_42")
    assert not nfa_fullmatch(r"[^0-9]+", "abc3def")
    assert nfa_fullmatch(r"[^0-9]+", "abc_def")
    assert not nfa_fullmatch(r"a.b", "a\nb")


def test_escapes_and_errors():
    assert nfa_fullmatch(r"\d+\.\d+", "3.14159")
    assert not nfa_fullmatch(r"\d+\.\d+", "3a14")
    assert nfa_fullmatch(r"\w+\s+\w+", "foo_1   bar2")
    assert nfa_fullmatch(r"a\*b\+c\?", "a*b+c?")
    for bad in ["(abc", "abc)", "*abc", "[a-z", "abc\\"]:
        with pytest.raises(ValueError):
            nfa_fullmatch(bad, "abc")


def test_leftmost_longest_search():
    assert nfa_search(r"a+|ab+", "xxabbbxx") == (2, 6)
    assert nfa_search(r"\d+", "no digits") is None
    assert nfa_search(r"b*", "aaa") == (0, 0)
    assert nfa_search(r"(foo|foobar)", "zzfoobarzz") == (2, 8)


def test_no_catastrophic_backtracking():
    evil = "(a+)+b"
    assert not nfa_fullmatch(evil, "a" * 35 + "c")
    assert nfa_fullmatch(evil, "a" * 35 + "b")
    assert nfa_fullmatch("(a|a)*b", "a" * 30 + "b")
    assert not nfa_fullmatch("(a|a)*b", "a" * 30 + "c")
