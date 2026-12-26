from solution import earley_parse


def test_left_recursive_arithmetic():
    g = {
        "E": [["E", "+", "T"], ["T"]],
        "T": [["T", "*", "F"], ["F"]],
        "F": [["(", "E", ")"], ["n"]],
    }
    assert earley_parse(g, "E", ["n", "+", "n", "*", "(", "n", "+", "n", ")"]) is True
    assert earley_parse(g, "E", ["n", "+", "*", "n"]) is False


def test_nullable_and_epsilon_chains():
    g = {
        "S": [["A", "B", "C"]],
        "A": [["a"], []],
        "B": [["A", "B"], []],
        "C": [["c"]],
    }
    assert earley_parse(g, "S", ["c"]) is True
    assert earley_parse(g, "S", ["a", "a", "a", "c"]) is True
    assert earley_parse(g, "S", ["a", "a"]) is False


def test_ambiguous_grammar_no_hang():
    g = {"S": [["S", "S"], ["a"], []]}
    assert earley_parse(g, "S", []) is True
    assert earley_parse(g, "S", ["a"] * 12) is True


def test_rejects_invalid_strings():
    g = {"S": [["(", "S", ")"], ["S", "S"], []]}
    assert earley_parse(g, "S", ["(", "(", ")", "(", ")", ")"]) is True
    assert earley_parse(g, "S", ["(", ")", ")"]) is False
    assert earley_parse(g, "S", ["("]) is False
