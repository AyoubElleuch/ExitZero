"""Tests for ExitZero headless CI regression mode (`python -m backend.cli ci`)."""

from __future__ import annotations

import json
from pathlib import Path

from backend.cli import evaluate_ci_gates, main as cli_main
from backend.config import Settings


def test_evaluate_ci_gates_pass_and_fail():
    ok = evaluate_ci_gates(
        status="completed",
        checks_passed=68,
        check_count=72,
        tasks_verified=17,
        task_count=18,
        cost_usd=0.18,
        wall_time_ms=42_000,
        min_pass_pct=90.0,
        max_cost_usd=0.50,
        max_wall_s=60.0,
    )
    assert ok["passed"] is True
    assert ok["pass_pct"] == 94.44
    assert all(g["ok"] for g in ok["gates"])

    fail_pass = evaluate_ci_gates(
        status="completed",
        checks_passed=60,
        check_count=72,
        tasks_verified=15,
        task_count=18,
        cost_usd=0.10,
        wall_time_ms=20_000,
        min_pass_pct=90.0,
    )
    assert fail_pass["passed"] is False

    fail_cost = evaluate_ci_gates(
        status="completed",
        checks_passed=72,
        check_count=72,
        tasks_verified=18,
        task_count=18,
        cost_usd=0.95,
        wall_time_ms=20_000,
        min_pass_pct=90.0,
        max_cost_usd=0.50,
    )
    assert fail_cost["passed"] is False

    fail_wall = evaluate_ci_gates(
        status="completed",
        checks_passed=72,
        check_count=72,
        tasks_verified=18,
        task_count=18,
        cost_usd=0.10,
        wall_time_ms=130_000,
        min_pass_pct=90.0,
        max_wall_s=60.0,
    )
    assert fail_wall["passed"] is False


def test_cli_ci_from_run_writes_reports_and_exit_codes(tmp_path: Path, monkeypatch):
    runs_dir = tmp_path / "runs"
    run_id = "20261227-012000-cafe"
    rdir = runs_dir / run_id
    rdir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Settings, "runs_dir", property(lambda self: runs_dir))

    (rdir / "manifest.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "pack_id": "core-72",
                "status": "completed",
                "effort": "low",
                "models": {"executor": "openai::gpt-4o-mini"},
                "totals": {
                    "checks_passed": 68,
                    "tasks_verified": 17,
                    "task_count": 18,
                    "cost_usd": 0.12,
                    "wall_time_ms": 35_000,
                },
            }
        ),
        encoding="utf-8",
    )
    (rdir / "summary.json").write_text(
        json.dumps(
            {
                "status": "completed",
                "task_count": 18,
                "wall_time_ms": 35_000,
                "tasks": {
                    "topo_sort": {"verified": True},
                    "cron_next": {"verified": False},
                },
            }
        ),
        encoding="utf-8",
    )

    json_out = tmp_path / "out" / "ci.json"
    md_out = tmp_path / "out" / "ci.md"

    # Passing threshold (90% <= 94.4%) -> exit 0
    rc_pass = cli_main(
        [
            "ci",
            "--from-run",
            run_id,
            "--min-pass",
            "90",
            "--max-cost",
            "0.50",
            "--max-wall-s",
            "60",
            "--json-out",
            str(json_out),
            "--markdown-out",
            str(md_out),
        ]
    )
    assert rc_pass == 0
    report = json.loads(json_out.read_text(encoding="utf-8"))
    assert report["passed"] is True
    assert report["failed_tasks"] == ["cron_next"]
    md_text = md_out.read_text(encoding="utf-8")
    assert "ExitZero CI Eval — PASS" in md_text
    assert "`cron_next`" in md_text

    # Failing threshold (98% > 94.4%) -> exit 1
    rc_fail = cli_main(["ci", "--from-run", run_id, "--min-pass", "98"])
    assert rc_fail == 1
