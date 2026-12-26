"""Minimal privacy scrubbing, fail-closed audit, and static export parity tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.export import export_run
from backend.recorder import read_events
from backend.scrub import ScrubAuditError, audit_bundle, build_scrub_context, scrub_value
from backend.state import fold_events


def test_scrub_and_fail_closed_audit(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("EXITZERO_FAKE_API_KEY", "sk-or-v1-supersecretcanary123456")
    ctx = build_scrub_context(run_dir=tmp_path / "run1")

    dirty = {
        "msg": r"Error at C:\Users\alice\AppData\Local\Temp\x.py key=sk-or-v1-supersecretcanary123456 email=bob@example.com",
        "cost_usd": 0.0042,
        "seq": 1,
    }
    clean = scrub_value(dirty, ctx)
    assert clean["cost_usd"] == 0.0042 and clean["seq"] == 1
    assert "sk-or-v1-" not in clean["msg"]
    assert "bob@example.com" not in clean["msg"]
    assert "AppData" not in clean["msg"]

    # Audit passes on scrubbed file
    ok_dir = tmp_path / "ok"
    ok_dir.mkdir()
    (ok_dir / "out.json").write_text(json.dumps(clean), encoding="utf-8")
    audit_bundle(ok_dir, ctx)

    # Audit fails closed on leaked secret without printing secret in exception
    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    (bad_dir / "leak.txt").write_text("oops sk-or-v1-supersecretcanary123456", encoding="utf-8")
    with pytest.raises(ScrubAuditError) as exc_info:
        audit_bundle(bad_dir, ctx)
    assert "supersecretcanary" not in str(exc_info.value)


def test_export_bundle_preserves_reducer_state(tmp_path: Path) -> None:
    golden = json.loads(
        (Path(__file__).resolve().parent / "fixtures" / "reducer_golden.json").read_text(encoding="utf-8")
    )
    run_id = "20261226-143000-0001"
    runs_dir = tmp_path / "runs"
    rdir = runs_dir / run_id
    rdir.mkdir(parents=True)
    with (rdir / "events.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for ev in golden["events"]:
            fh.write(json.dumps(ev, ensure_ascii=False, separators=(",", ":")) + "\n")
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
                "pricing_snapshot": {},
                "totals": golden["expected"]["totals"],
                "provenance": {"events_sha256_raw_prefix": golden["expected"]["totals"]["events_sha256"]},
            }
        ),
        encoding="utf-8",
    )

    replays_dir = tmp_path / "replays"
    res = export_run(run_id, slug="golden-test", title="Golden Test", featured=True, runs_dir=runs_dir, replays_dir=replays_dir)
    assert res["slug"] == "golden-test"
    assert (replays_dir / "index.json").exists()
    assert (replays_dir / "bench.json").exists()
    assert (replays_dir / "site-config.json").exists()

    exported_events = read_events(replays_dir / "golden-test")
    exported_state = fold_events(exported_events)
    assert len(exported_events) == len(golden["events"])
    assert [c["status"] for c in exported_state["checks"]] == [c["status"] for c in golden["expected"]["checks"]]
    assert exported_state["cost"] == golden["expected"]["cost"]
