"""Write-ahead JSONL event recorder, atomic JSON writer, and event reader."""

from __future__ import annotations

import asyncio
import datetime
import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any, Callable, Optional

from backend.events import EventAdapter, Stage


def utc_now_iso_ms() -> str:
    """ISO-8601 UTC timestamp with millisecond precision and trailing Z."""
    return (
        datetime.datetime.now(datetime.timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def make_run_id(now: Optional[datetime.datetime] = None) -> str:
    """Generate short 19-char run ID: YYYYMMDD-HHMMSS-<4 hex>."""
    dt = now or datetime.datetime.now(datetime.timezone.utc)
    return f"{dt.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"


def write_json_atomic(path: Path, payload: Any) -> None:
    """Atomically write JSON via sibling .tmp file and os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(3)}.tmp")
    data = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    tmp_path.write_text(data, encoding="utf-8")
    os.replace(tmp_path, path)


def read_events(
    run_dir: Path,
    after_seq: int = 0,
    upto_seq: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Read recorded events from runs/<run_id>/events.jsonl filtered by seq bounds."""
    events_path = run_dir / "events.jsonl"
    if not events_path.exists():
        return []
    out: list[dict[str, Any]] = []
    with events_path.open("rb") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line:
                continue
            ev = json.loads(line.decode("utf-8"))
            seq = int(ev.get("seq", 0))
            if seq <= after_seq:
                continue
            if upto_seq is not None and seq > upto_seq:
                break
            out.append(ev)
    return out


def compute_prefix_sha256(run_dir: Path) -> str:
    """SHA-256 hex digest over all exact bytes preceding the final run_completed line.

    If run_completed has not yet been written, hashes the entire events.jsonl file.
    """
    events_path = run_dir / "events.jsonl"
    if not events_path.exists():
        return hashlib.sha256(b"").hexdigest()

    raw = events_path.read_bytes()
    if not raw:
        return hashlib.sha256(b"").hexdigest()

    # Check whether the final non-empty line is a run_completed event
    lines = raw.splitlines(keepends=True)
    if lines:
        last_line = lines[-1].strip()
        if last_line:
            try:
                last_ev = json.loads(last_line.decode("utf-8"))
                if last_ev.get("type") == "run_completed":
                    prefix = b"".join(lines[:-1])
                    return hashlib.sha256(prefix).hexdigest()
            except Exception:
                pass
    return hashlib.sha256(raw).hexdigest()


class RunRecorder:
    """Append-only WAL JSONL writer with monotonic t_ms and contiguous seq."""

    def __init__(
        self,
        run_id: str,
        run_dir: Path,
        *,
        on_event: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> None:
        self.run_id = run_id
        self.run_dir = run_dir
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.events_path = self.run_dir / "events.jsonl"
        self._lock = asyncio.Lock()
        self._fh = self.events_path.open("ab")
        self._t0: Optional[float] = None
        self.last_seq: int = 0
        self.last_t_ms: int = 0
        self.current_stage: Stage = "live"
        self.byte_offsets: dict[int, int] = {}
        self.events: list[dict[str, Any]] = []
        self._on_event = on_event
        self._closed = False

    def current_elapsed_ms(self) -> int:
        if self._t0 is None:
            return 0
        elapsed = int((time.monotonic() - self._t0) * 1000)
        return max(self.last_t_ms, elapsed)

    async def emit(self, event_type: str, data: dict[str, Any]) -> dict[str, Any]:
        """Validate, serialize, flush to WAL, and publish one event."""
        async with self._lock:
            if self._closed:
                raise RuntimeError("RunRecorder is already closed")

            seq = self.last_seq + 1
            if event_type == "run_started":
                self._t0 = time.monotonic()
                t_ms = 0
                self.current_stage = "live"
            else:
                if self._t0 is None:
                    self._t0 = time.monotonic()
                raw_t = int((time.monotonic() - self._t0) * 1000)
                t_ms = max(self.last_t_ms, raw_t)

            if event_type == "stage_changed":
                self.current_stage = data["stage"]
            elif event_type == "run_completed":
                status = data.get("status")
                self.current_stage = "done" if status == "completed" else status

            raw_env: dict[str, Any] = {
                "v": 1,
                "seq": seq,
                "run_id": self.run_id,
                "ts": utc_now_iso_ms(),
                "t_ms": t_ms,
                "stage": self.current_stage,
                "type": event_type,
                "data": data,
            }
            validated = EventAdapter.validate_python(raw_env).model_dump(mode="json")
            line_bytes = (
                json.dumps(validated, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                + b"\n"
            )
            offset = self._fh.tell()
            self._fh.write(line_bytes)
            self._fh.flush()

            self.byte_offsets[seq] = offset
            self.last_seq = seq
            self.last_t_ms = t_ms
            self.events.append(validated)

        # Notify subscriber outside lock (non-blocking)
        if self._on_event is not None:
            self._on_event(validated)
        return validated

    def close(self) -> None:
        if not self._closed:
            self._fh.flush()
            self._fh.close()
            self._closed = True
