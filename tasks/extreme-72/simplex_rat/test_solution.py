from fractions import Fraction
from solution import solve_lp


def test_standard_maximization():
    # Maximize 3x + 2y s.t. x + y <= 4, x <= 2, y <= 3
    st, val, x = solve_lp([3, 2], [([1, 1], "<=", 4), ([1, 0], "<=", 2), ([0, 1], "<=", 3)])
    assert st == "optimal"
    assert val == Fraction(10)
    assert x == [Fraction(2), Fraction(2)]


def test_two_phase_ge_and_eq():
    # Maximize x + 2y s.t. x + y = 5, x >= 1, y <= 3
    st, val, x = solve_lp([1, 2], [([1, 1], "=", 5), ([1, 0], ">=", 1), ([0, 1], "<=", 3)])
    assert st == "optimal"
    assert val == Fraction(8)
    assert x == [Fraction(2), Fraction(3)]


def test_infeasible_and_unbounded():
    st1, _, _ = solve_lp([1, 1], [([1, 1], "<=", 2), ([1, 1], ">=", 5)])
    assert st1 == "infeasible"
    st2, _, _ = solve_lp([1, 1], [([1, -1], "<=", 1)])
    assert st2 == "unbounded"


def test_degenerate_anti_cycling():
    # Beale's classic cycling example (Bland's rule terminates cleanly)
    c = [Fraction(3, 4), Fraction(-20), Fraction(1, 2), Fraction(-6)]
    cons = [
        ([Fraction(1, 4), Fraction(-8), Fraction(-1), Fraction(9)], "<=", 0),
        ([Fraction(1, 2), Fraction(-12), Fraction(-1, 2), Fraction(3)], "<=", 0),
        ([Fraction(0), Fraction(0), Fraction(1), Fraction(0)], "<=", 1),
    ]
    st, val, _ = solve_lp(c, cons)
    assert st == "optimal"
    assert val == Fraction(5, 4)
