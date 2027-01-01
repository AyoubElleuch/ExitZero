import pytest
from solution import parse_csv_nested


def test_basic_nested_headers():
    text = "id,user.name,user.addr.city\n1,Alice,NYC\n2,Bob,LA\n"
    assert parse_csv_nested(text) == [
        {"id": "1", "user": {"name": "Alice", "addr": {"city": "NYC"}}},
        {"id": "2", "user": {"name": "Bob", "addr": {"city": "LA"}}},
    ]


def test_quoted_commas_and_escaped_quotes():
    text = 'id,meta.note\n1,"hello, ""world"""\n2,"a,b,c"\n'
    assert parse_csv_nested(text) == [
        {"id": "1", "meta": {"note": 'hello, "world"'}},
        {"id": "2", "meta": {"note": "a,b,c"}},
    ]
    text = '\r\nid,meta.note\r\n1,"top\r\n\r\nbottom"\r\n\r\n2,""\r\n'
    assert parse_csv_nested(text) == [
        {"id": "1", "meta": {"note": "top\r\n\r\nbottom"}},
        {"id": "2", "meta": {"note": ""}},
    ]


def test_ragged_rows_padded_and_truncated():
    text = "a,b.c,b.d\n1\n2,3,4,5,6\n"
    assert parse_csv_nested(text) == [
        {"a": "1", "b": {"c": "", "d": ""}},
        {"a": "2", "b": {"c": "3", "d": "4"}},
    ]


def test_empty_input_and_path_conflict():
    assert parse_csv_nested("") == []
    assert parse_csv_nested("a,b\n") == []
    with pytest.raises(ValueError):
        parse_csv_nested("a,a.b\n1,2\n")
