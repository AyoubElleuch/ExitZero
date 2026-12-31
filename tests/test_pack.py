"""Minimal pack validation and negative-control discrimination tests."""

from __future__ import annotations

import json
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


def test_core_72_pack_loads_and_verifies_reference_solutions() -> None:
    pack = load_pack("core-72")
    assert len(pack.task_ids) == 18
    assert pack.check_count == 72
    assert verify_pack("core-72", quiet=True) is True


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
