import pytest
from solution import eval_expr


def test_precedence_and_power():
    assert eval_expr("2 ** 3 ** 2") == 512.0
    assert eval_expr("-2 ** 2") == -4.0
    assert eval_expr("2 ** -3") == 0.125
    assert eval_expr("1 + 2 * 3 - 4 / 2") == 5.0


def test_short_circuit_and_ternary():
    assert eval_expr("0 && (1 / 0)") == 0.0
    assert eval_expr("1 || (1 / 0)") == 1.0
    assert eval_expr("x > 0 ? 10 / x : -1", {"x": 0}) == -1.0
    assert eval_expr("x > 0 ? 10 / x : -1", {"x": 2}) == 5.0
    assert eval_expr("0 ? missing : 1 ? 7 : 1 / 0") == 7
    assert eval_expr("0 || 2 && 3") == 1.0
    assert eval_expr("1 || missing && 1 / 0") == 1.0


def test_let_scoping_and_builtins():
    assert eval_expr("let x = 3 in let y = x * 2 in clamp(y + 10, 0, 12)") == 12.0
    assert eval_expr("let x = 5 in (let x = 2 in x) + x") == 7.0
    assert eval_expr("min(10, max(-3, abs(-7)))") == 7.0


def test_errors_and_div_zero():
    for bad in ["1 / 0", "unknown + 1", "abs(1, 2)", "1 + * 2", "(1 + 2"]:
        with pytest.raises(ValueError):
            eval_expr(bad)
