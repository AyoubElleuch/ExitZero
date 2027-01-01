import pytest
from solution import eval_expr


def test_precedence_and_parentheses():
    assert eval_expr("1 + 2 * 3") == 7.0
    assert eval_expr("(1 + 2) * 3 - 4 / 2") == 7.0
    assert abs(eval_expr("(.5 + 1.5) * 2.5") - 5.0) < 1e-9


def test_right_assoc_power_and_unary():
    assert eval_expr("2 ** 3 ** 2") == 512.0
    assert eval_expr("-2 ** 2") == -4.0
    assert eval_expr("(-2) ** 2") == 4.0
    assert abs(eval_expr("2 ** -3") - 0.125) < 1e-9
    assert eval_expr("--5 + +3") == 8.0


def test_floor_div_and_modulo():
    assert eval_expr("-7 // 2") == -4.0
    assert eval_expr("7 // 2") == 3.0
    assert eval_expr("10 % 3") == 1.0
    assert eval_expr("7 % -3") == -2.0
    assert eval_expr("18 // 4 % 3 * 2") == 2.0
    assert isinstance(eval_expr("8"), float)


def test_errors_and_div_by_zero():
    for bad in ["", "   ", "1 / 0", "5 // 0", "5 % 0", "(1 + 2", "1 + * 2", "abc"]:
        with pytest.raises(ValueError):
            eval_expr(bad)
    for bad in ["1 2", "2(3)", "3.4.5", "1 + 2)", "()"]:
        with pytest.raises(ValueError):
            eval_expr(bad)
