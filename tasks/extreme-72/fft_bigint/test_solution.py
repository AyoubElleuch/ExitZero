import pytest
from solution import MOD, poly_mul, poly_inv


def test_poly_mul_small_and_zero():
    assert poly_mul([1, 2, 3], [4, 5]) == [4, 13, 22, 15]
    assert poly_mul([], [1, 2]) == []
    assert poly_mul([0, 0], [1, 2]) == []


def test_poly_inv_verification():
    a = [3, 1, 4, 1, 5, 9]
    inv = poly_inv(a, 12)
    prod = poly_mul(a, inv)[:12]
    assert prod == [1] + [0] * 11


def test_poly_inv_errors():
    with pytest.raises(ValueError):
        poly_inv([], 4)
    with pytest.raises(ValueError):
        poly_inv([0, 1, 2], 4)


def test_large_ntt_performance():
    # (1 - x)^-1 = 1 + x + x^2 + ... + x^(n-1)
    n = 2048
    inv = poly_inv([1, MOD - 1], n)
    assert inv == [1] * n
    # Dense factors with a known triangular product, including modular wraparound.
    assert MOD == 998244353
    size = 8193
    product = poly_mul([MOD - 1] * size, [2] * size)
    assert product == [(-2 * min(i + 1, 2 * size - 1 - i)) % MOD for i in range(2 * size - 1)]
