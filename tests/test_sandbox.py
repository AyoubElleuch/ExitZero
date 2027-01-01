"""Minimal unit tests for cross-OS sandbox runner (timeouts, caps, env, JUnit)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import psutil
import pytest

from backend.sandbox import build_clean_env, parse_junit, run_pytest_sandbox


@pytest.mark.parametrize("cases", [
    '<testcase name="a"><failure/></testcase><testcase name="a"/>',
    '<testcase name="a" time="nan"/>',
    '<testcase name="a" time="inf"/>',
    '<testcase name="a" time="-1"/>',
    '<testcase name="a" time="unknown"/>',
])
def test_ambiguous_junit_cannot_earn_credit(tmp_path: Path, cases: str) -> None:
    path = tmp_path / "report.xml"
    path.write_text(f'<testsuite>{cases}<testcase name="b"/></testsuite>', encoding="utf-8")
    results = parse_junit(path, ["a", "b"], exit_code=1, timed_out=False, timeout_s=1, output_text="")
    assert [r["test_name"] for r in results] == ["a", "b"]
    assert all(r["reason"] == "collection_error" for r in results)


def test_blank_junit_error_preserves_other_results(tmp_path: Path) -> None:
    path = tmp_path / "report.xml"
    path.write_text(
        '<testsuite><testcase name="b"/><testcase name="a"><error>  </error></testcase></testsuite>',
        encoding="utf-8",
    )
    results = parse_junit(path, ["a", "b"], exit_code=1, timed_out=False, timeout_s=1, output_text="")
    assert results[0]["reason"] == "error" and results[0]["message"] == "error"
    assert results[1]["status"] == "passed"


def _write_sample_tests(path: Path) -> None:
    path.write_text(
        "from solution import val\n"
        "def test_a(): assert val() == 1\n"
        "def test_b(): assert val() == 1\n"
        "def test_c(): assert val() == 1\n"
        "def test_d(): assert val() == 1\n",
        encoding="utf-8",
    )


def test_timeout_kills_process_tree_and_zero_orphans(tmp_path: Path) -> None:
    tf = tmp_path / "t.py"
    _write_sample_tests(tf)
    res = run_pytest_sandbox(
        attempt_dir=tmp_path / "run_to",
        test_source_file=tf,
        code="def val():\n    while True:\n        pass\n",
        test_names=["test_a", "test_b", "test_c", "test_d"],
        timeout_s=1.5,
    )
    assert res.timed_out is True
    assert res.suite_passed is False
    assert all(r["reason"] == "timeout" for r in res.results)
    children = psutil.Process().children(recursive=True)
    assert len(children) == 0


def test_output_cap_and_secret_free_env(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("EXITZERO_TEST_CANARY_SECRET", "super-secret-value")
    env = build_clean_env(tmp_path / "env_dir", sys.executable)
    out = subprocess.check_output(
        [sys.executable, "-c", "import os; print('EXITZERO_TEST_CANARY_SECRET' in os.environ)"],
        env=env,
        text=True,
    )
    assert out.strip() == "False"

    tf = tmp_path / "t2.py"
    tf.write_text(
        "from solution import val\n"
        "def test_a(): assert val() == 1, 'x' * (1500 * 1024)\n"
        "def test_b(): assert True\n"
        "def test_c(): assert True\n"
        "def test_d(): assert True\n",
        encoding="utf-8",
    )
    res = run_pytest_sandbox(
        attempt_dir=tmp_path / "run_cap",
        test_source_file=tf,
        code="def val(): return 0\n",
        test_names=["test_a", "test_b", "test_c", "test_d"],
        timeout_s=10.0,
    )
    assert res.output_truncated is True
    assert len(res.output_text.encode("utf-8")) <= 1_048_576


def test_junit_outcomes_pass_partial_skip_and_import_error(tmp_path: Path) -> None:
    tf = tmp_path / "t3.py"
    tf.write_text(
        "import pytest\n"
        "from solution import f\n"
        "def test_1(): assert f(1) == 1\n"
        "def test_2(): assert f(2) == 2\n"
        "def test_3(): assert f(3) == 99\n"
        "def test_4(): pytest.skip('nope')\n",
        encoding="utf-8",
    )
    res = run_pytest_sandbox(
        attempt_dir=tmp_path / "run_mix",
        test_source_file=tf,
        code="def f(x): return x\n",
        test_names=["test_1", "test_2", "test_3", "test_4"],
        timeout_s=10.0,
    )
    assert res.exit_code == 1
    assert res.suite_passed is False
    by = {r["test_name"]: r for r in res.results}
    assert by["test_1"]["status"] == "passed"
    assert by["test_2"]["status"] == "passed"
    assert by["test_3"]["reason"] == "assertion"
    assert by["test_4"]["status"] == "failed" and by["test_4"]["reason"] == "skipped"

    res_err = run_pytest_sandbox(
        attempt_dir=tmp_path / "run_err",
        test_source_file=tf,
        code="raise RuntimeError('import boom')\n",
        test_names=["test_1", "test_2", "test_3", "test_4"],
        timeout_s=10.0,
    )
    assert res_err.suite_passed is False
    assert all(r["reason"] == "collection_error" for r in res_err.results)
