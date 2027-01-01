"""Tests for Side-by-Side Run Comparison API (/api/runs/compare)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.inspectors import build_run_comparison
from backend.server import create_app


def _seed_fake_run(
    runs_dir: Path,
    run_id: str,
    *,
    model: str,
    checks_passed: int,
    tasks_verified: int,
    cost_usd: float,
    wall_ms: int,
    topo_code: str,
    topo_verified: bool,
) -> None:
    rdir = runs_dir / run_id
    rdir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "run_id": run_id,
        "pack_id": "core-72",
        "status": "completed",
        "effort": "low",
        "models": {"executor": model},
        "totals": {
            "checks_passed": checks_passed,
            "tasks_verified": tasks_verified,
            "task_count": 18,
            "cost_usd": cost_usd,
            "wall_time_ms": wall_ms,
            "retries_used": 0,
        },
    }
    (rdir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    # Minimal canonical event log matching reducer schema
    events = [
        {
            "seq": 1,
            "t_ms": 0,
            "ts": "2026-12-27T00:00:00.000Z",
            "run_id": run_id,
            "type": "run_started",
            "data": {
                "pack_id": "core-72",
                "pack_version": "1.0.0",
                "pack_hash": "sha256:test",
                "models": {"executor": model, "orchestrator": None},
                "config": {
                    "lane_count": 10,
                    "concurrency_cap": 10,
                    "effort": "low",
                    "max_output_tokens": 4096,
                    "budget_usd": 2.0,
                    "max_attempts": 3,
                    "pytest_timeout_s": 15.0,
                    "llm_review": False,
                    "cache_ttl": "5m",
                    "prompt_options": {"spec": True, "sig": True, "trace": True},
                },
                "tasks": [
                    {
                        "task_id": "topo_sort",
                        "title": "Deterministic topological sort",
                        "tag": "DAG-SORT",
                        "test_names": ["t1", "t2", "t3", "t4"],
                    }
                ],
            },
        },
        {
            "seq": 2,
            "t_ms": 500,
            "ts": "2026-12-27T00:00:00.500Z",
            "run_id": run_id,
            "type": "task_finished",
            "data": {
                "task_id": "topo_sort",
                "worker_id": "exec-1",
                "status": "verified" if topo_verified else "failed",
                "verified": topo_verified,
                "attempts_used": 1,
                "passed": 4 if topo_verified else 2,
                "total_checks": 4,
                "total_cost_usd": cost_usd,
                "total_tokens": 500,
                "duration_ms": 500,
            },
        },
    ]
    with (rdir / "events.jsonl").open("w", encoding="utf-8") as f:
        for ev in events:
            f.write(json.dumps(ev) + "\n")

    art = rdir / "artifacts" / "tasks" / "topo_sort" / "attempt_1"
    art.mkdir(parents=True, exist_ok=True)
    (art / "code.py").write_text(topo_code, encoding="utf-8")


def test_compare_runs_endpoint(tmp_path: Path, monkeypatch):
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Settings, "runs_dir", property(lambda self: runs_dir))

    run_a = "20261227-010000-aaaa"
    run_b = "20261227-010500-bbbb"
    _seed_fake_run(
        runs_dir,
        run_a,
        model="openai/gpt-4o",
        checks_passed=64,
        tasks_verified=16,
        cost_usd=0.12,
        wall_ms=10000,
        topo_code="def topo_sort(n, e):\n    return n\n",
        topo_verified=False,
    )
    _seed_fake_run(
        runs_dir,
        run_b,
        model="anthropic/claude-sonnet",
        checks_passed=72,
        tasks_verified=18,
        cost_usd=0.08,
        wall_ms=8000,
        topo_code="def topo_sort(n, e):\n    return sorted(n)\n",
        topo_verified=True,
    )

    settings = Settings()
    client = TestClient(create_app(settings))

    resp = client.get(f"/api/runs/compare?run_a={run_a}&run_b={run_b}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["same_pack"] is True
    assert body["same_pack_revision"] is True  # hashes recovered from the event logs
    assert [row["task_id"] for row in body["tasks"]] == ["topo_sort"]
    assert body["counts"] == {"both_pass": 0, "both_fail": 0, "only_a": 0, "only_b": 1}
    assert body["deltas"]["checks"] == 8
    assert body["deltas"]["tasks"] == 2
    assert body["deltas"]["cost_usd"] == -0.04
    assert body["deltas"]["wall_time_ms"] == -2000

    topo = next(t for t in body["tasks"] if t["task_id"] == "topo_sort")
    assert topo["outcome_diff"] == "only_b"
    assert "-    return n" in topo["unified_diff"]
    assert "+    return sorted(n)" in topo["unified_diff"]

    manifest_path = runs_dir / run_b / "manifest.json"
    updated = json.loads(manifest_path.read_text(encoding="utf-8"))
    updated["pack_hash"] = "sha256:changed"
    manifest_path.write_text(json.dumps(updated), encoding="utf-8")
    revised = client.get(f"/api/runs/compare?run_a={run_a}&run_b={run_b}").json()
    assert revised["same_pack"] is True and revised["same_pack_revision"] is False
    assert revised["run_a"]["pack_hash"] == "sha256:test"
    assert revised["run_b"]["pack_hash"] == "sha256:changed"


def test_comparison_honors_failed_review_and_zero_terminal_score(tmp_path: Path):
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    right.mkdir()
    events = [
        ("task_finished", {"task_id": "a", "verified": True, "passed": 4}),
        ("review_task_result", {"task_id": "a", "clean_room_ok": False, "clean_room_passed": 0}),
        ("run_completed", {"checks_passed": 0, "cost_usd": 0.25, "tokens": {"total": 85}}),
    ]
    (left / "events.jsonl").write_text(
        "".join(json.dumps({"type": kind, "data": data}) + "\n" for kind, data in events),
        encoding="utf-8",
    )
    (right / "summary.json").write_text(json.dumps({
        "tasks": {"a": {"verified": True, "last_passed_count": 4}},
        "config": {"models": {"executor": "recorded-model"}},
        "cost": {"cost_usd_total": 0.12},
        "totals": {"checks_passed": 4},
    }), encoding="utf-8")
    result = build_run_comparison(left, right)
    assert result["same_pack_revision"] is None
    assert result["run_a"]["checks_passed"] == 0
    assert result["run_a"]["tokens_total"] == 85
    assert result["run_b"]["model"] == "recorded-model"
    assert result["deltas"]["cost_usd"] == -0.13
    task = next(t for t in result["tasks"] if t["task_id"] == "a")
    assert task["outcome_diff"] == "only_b"
    assert task["checks_delta"] == 4


def test_different_task_lists_do_not_create_failures(tmp_path: Path):
    for side, names in [("a", ["old", "shared"]), ("b", ["shared", "new"])]:
        folder = tmp_path / side
        folder.mkdir()
        (folder / "summary.json").write_text(json.dumps({
            "config": {"pack_id": "custom"},
            "tasks": {name: {"verified": True, "last_passed_count": 4} for name in names},
        }), encoding="utf-8")
    result = build_run_comparison(tmp_path / "a", tmp_path / "b")
    assert [row["task_id"] for row in result["tasks"]] == ["shared"]
    assert result["counts"] == {"both_pass": 1, "both_fail": 0, "only_a": 0, "only_b": 0}
