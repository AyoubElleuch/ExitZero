import pytest
from solution import parse_md_table


def test_basic_table_and_alignments():
    md = """
    | Name | Score | Rank |
    | :--- | :---: | ---: |
    | Alice | 95 | 1 |
    | Bob | 88 | 2 |
    """
    assert parse_md_table(md) == {
        "headers": ["Name", "Score", "Rank"],
        "alignments": ["left", "center", "right"],
        "rows": [["Alice", "95", "1"], ["Bob", "88", "2"]],
    }


def test_escaped_pipes_inside_cells():
    md = "| Expr | Val |\n| --- | --- |\n| a \\| b | 1 |\n"
    assert parse_md_table(md) == {
        "headers": ["Expr", "Val"],
        "alignments": ["left", "left"],
        "rows": [["a | b", "1"]],
    }


def test_ragged_rows_pad_and_truncate():
    md = "| A | B | C |\n| --- | --- | --- |\n| 1 |\n| 2 | 3 | 4 | 5 |\n"
    assert parse_md_table(md)["rows"] == [["1", "", ""], ["2", "3", "4"]]
    assert parse_md_table("A|B|C\n---|:---:|---:\nx||z\n")["rows"] == [["x", "", "z"]]


def test_invalid_separator_raises():
    with pytest.raises(ValueError):
        parse_md_table("| A | B |\n| -- | --- |\n")
    with pytest.raises(ValueError):
        parse_md_table("| A | B |\n| --- |\n")
    with pytest.raises(ValueError):
        parse_md_table("| A |")
