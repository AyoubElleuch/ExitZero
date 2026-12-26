"""Minimal REST API, security guard, and inspector endpoint tests."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.server import create_app


def _seed_completed_run(runs_dir: Path) -> str:
    run_id = "20261226-143000-0001"
    rdir = runs_dir / run_id
    rdir.mkdir(parents=True, exist_ok=True)
    golden = json.loads(
        (Path(__file__).resolve().parent / "fixtures" / "reducer_golden.json").read_text(encoding="utf-8")
    )
    with (rdir / "events.jsonl").open("w", encoding="utf-8") as fh:
        for ev in golden["events"]:
            fh.write(json.dumps(ev, separators=(",", ":")) + "\n")
    (rdir / "summary.json").write_text(json.dumps(golden["expected"]), encoding="utf-8")
    (rdir / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "run_id": run_id,
                "pack_id": "core-72",
                "pack_version": "1.0.0",
                "pack_hash": golden["expected"]["config"]["pack_hash"],
                "status": "completed",
                "started_at": "2026-12-26T14:30:00.000Z",
                "ended_at": "2026-12-26T14:30:02.000Z",
                "wall_time_ms": golden["expected"]["wall_time_ms"],
                "models": {"executor": "deepseek/deepseek-v4.1-flash-1214:floor", "orchestrator": None},
                "config": golden["expected"]["config"],
                "totals": golden["expected"]["totals"],
                "provenance": {"events_sha256_raw_prefix": golden["expected"]["totals"]["events_sha256"]},
            }
        ),
        encoding="utf-8",
    )
    return run_id


def test_health_config_security_and_inspectors(tmp_path: Path, monkeypatch) -> None:
    settings = Settings()
    monkeypatch.setattr(Settings, "runs_dir", property(lambda self: tmp_path))
    run_id = _seed_completed_run(tmp_path)

    app = create_app(settings)
    client = TestClient(app)

    r_health = client.get("/api/health")
    assert r_health.status_code == 200 and r_health.json()["ok"] is True
    assert r_health.headers.get("cache-control") == "no-store"

    r_cfg = client.get("/api/config")
    assert r_cfg.status_code == 200
    assert r_cfg.json()["packs"][0]["check_count"] == 72

    # Security: cross-origin POST rejected 403; extra field rejected 422; bad run_id rejected 400
    r_csrf = client.post(
        "/api/runs",
        json={"model": "deepseek/deepseek-v4.1-flash-1214:floor"},
        headers={"Origin": "https://evil.example"},
    )
    assert r_csrf.status_code == 403

    r_extra = client.post(
        "/api/runs",
        json={"model": "deepseek/deepseek-v4.1-flash-1214:floor", "base_url": "http://evil"},
    )
    assert r_extra.status_code == 422

    assert client.get("/api/runs/..%2F..%2Fetc").status_code in (400, 404)
    assert client.get("/api/runs/not-a-valid-id").status_code == 400

    # Runs, events, inspectors, bench
    assert len(client.get("/api/runs").json()["runs"]) == 1
    ev_resp = client.get(f"/api/runs/{run_id}/events?after_seq=0").json()
    assert ev_resp["terminal"] is True and ev_resp["last_seq"] == 199

    ov = client.get(f"/api/runs/{run_id}/inspector/overview")
    assert ov.status_code == 200 and ov.json()["checks_summary"]["passed"] == 67

    ti = client.get(f"/api/runs/{run_id}/inspector/tasks/token_bucket")
    assert ti.status_code == 200 and ti.json()["task_id"] == "token_bucket"
