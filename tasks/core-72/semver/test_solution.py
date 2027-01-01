import pytest
from solution import compare_semver, parse_semver, satisfies


def test_strict_parse_and_leading_zeros():
    assert parse_semver("1.2.3") == (1, 2, 3, ())
    assert parse_semver("1.2.3-alpha.1+build.42") == (1, 2, 3, ("alpha", 1))
    for bad in ["01.0.0", "1.02.0", "1.2", "1.2.3-01", "1.2.3-", "1.2.3+"]:
        with pytest.raises(ValueError):
            parse_semver(bad)


def test_precedence_and_build_metadata():
    assert compare_semver("1.0.0-alpha", "1.0.0-alpha.1") == -1
    assert compare_semver("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
    assert compare_semver("1.0.0-rc.1", "1.0.0") == -1
    assert compare_semver("1.0.0+build.1", "1.0.0+build.99") == 0
    assert compare_semver("1.0.0-beta.10", "1.0.0-beta.2") == 1
    assert compare_semver("1.0.0-beta.10", "1.0.0-beta.a") == -1


def test_caret_ranges_zero_major_and_minor():
    assert satisfies("1.9.9", "^1.2.3") is True
    assert satisfies("2.0.0", "^1.2.3") is False
    assert satisfies("0.2.9", "^0.2.3") is True
    assert satisfies("0.3.0", "^0.2.3") is False
    assert satisfies("0.0.3", "^0.0.3") is True
    assert satisfies("0.0.4", "^0.0.3") is False


def test_tilde_and_compound_ranges():
    assert satisfies("1.2.9", "~1.2.3") is True
    assert satisfies("1.3.0", "~1.2.3") is False
    assert satisfies("1.5.0", ">=1.2.0 <2.0.0") is True
    assert satisfies("2.0.0", ">=1.2.0 <2.0.0") is False
