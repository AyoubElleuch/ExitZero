"""Minimal pack validation and negative-control discrimination tests."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from backend.pack import load_pack
from backend.verify_pack import _run_code_against_spec, verify_pack

BUGGY_PATH = Path(__file__).resolve().parent / "fixtures" / "buggy_snippets.json"


def test_verifier_never_falls_back_to_unsandboxed_pytest(monkeypatch, tmp_path: Path) -> None:
    spec = load_pack("core-72").tasks["token_bucket"]

    def unavailable(**kwargs):
        raise ImportError("sandbox dependency missing")

    monkeypatch.setattr("backend.verify_pack.PROJECT_ROOT", tmp_path)
    monkeypatch.setattr("backend.verify_pack.run_pytest_sandbox", unavailable)
    with pytest.raises(ImportError, match="sandbox dependency missing"):
        _run_code_against_spec(spec, spec.ref_solution_file.read_text(encoding="utf-8"))
    assert not list((tmp_path / "runs" / "_verify_tmp").iterdir())


@pytest.mark.parametrize("pack_id", ["core-72", "hard-72", "extreme-72"])
def test_pack_loads_and_verifies_reference_solutions(pack_id: str) -> None:
    pack = load_pack(pack_id)
    assert len(pack.task_ids) == 18
    assert pack.check_count == 72
    assert verify_pack(pack_id)


def test_parallel_verification_reports_failures_in_pack_order(monkeypatch, capsys) -> None:
    pack = load_pack("core-72")
    first, second = pack.task_ids[:2]
    second_started = threading.Event()

    def check(spec, code):
        if spec.task_id == first:
            assert second_started.wait(timeout=5), "expected overlapping checks"
        if spec.task_id == second:
            second_started.set()
            return {"ok": False, "passed": 3, "exit_code": 1, "guard_errors": []}
        return {"ok": True, "passed": 4, "exit_code": 0, "guard_errors": []}

    monkeypatch.setattr("backend.verify_pack.os.cpu_count", lambda: 2)
    monkeypatch.setattr("backend.verify_pack._run_code_against_spec", check)
    assert not verify_pack("core-72")
    rows = capsys.readouterr().out.splitlines()
    assert [row.split()[1] for row in rows[:-1]] == list(pack.task_ids)
    assert "[FAIL]" in rows[1]
    assert rows[-1].startswith("71/72 reference tests passed")


def test_buggy_negative_controls_fail_expected_tests() -> None:
    pack = load_pack("core-72")
    snippets = json.loads(BUGGY_PATH.read_text(encoding="utf-8"))
    assert len(snippets) >= 6
    for item in snippets:
        spec = pack.tasks[item["task_id"]]
        res = _run_code_against_spec(spec, item["code"])
        assert res["ok"] is False, f"Buggy snippet for {spec.task_id} unexpectedly passed"
        for expected_fail in item["expected_failing"]:
            assert expected_fail in res["failed_tests"], (
                f"{spec.task_id}: expected {expected_fail} in {res['failed_tests']}"
            )
