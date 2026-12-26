"""Minimal WebSocket WAL backfill and terminal close (4000) tests."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.server import create_app


def test_ws_backfill_and_terminal_close(tmp_path: Path, monkeypatch) -> None:
    settings = Settings()
    monkeypatch.setattr(Settings, "runs_dir", property(lambda self: tmp_path))

    run_id = "20261226-143000-0002"
    rdir = tmp_path / run_id
    rdir.mkdir(parents=True)
    golden = json.loads(
        (Path(__file__).resolve().parent / "fixtures" / "reducer_golden.json").read_text(encoding="utf-8")
    )
    with (rdir / "events.jsonl").open("w", encoding="utf-8") as fh:
        for ev in golden["events"]:
            fh.write(json.dumps(ev, separators=(",", ":")) + "\n")

    app = create_app(settings)
    client = TestClient(app)

    with client.websocket_connect(f"/ws/runs/{run_id}?after_seq=195") as ws:
        hello = ws.receive_json()
        assert hello["control"] == "hello" and hello["last_seq"] == 199
        received_seqs = []
        while True:
            msg = ws.receive_json()
            if msg.get("control") == "end":
                assert msg["status"] == "completed"
                assert msg["last_seq"] == 199
                break
            received_seqs.append(msg["seq"])
        assert received_seqs == [196, 197, 198, 199]
