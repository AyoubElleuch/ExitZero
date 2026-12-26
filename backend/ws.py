"""WebSocket live event hub with WAL backfill, bounded queues, and clean close codes."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from backend.recorder import read_events

MAX_SUBSCRIBERS = 16
SUBSCRIBER_QUEUE_MAX = 1000
HEARTBEAT_INTERVAL_S = 15.0


class _Subscriber:
    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=SUBSCRIBER_QUEUE_MAX)
        self.overflowed = False


class WsHub:
    """In-memory pub/sub hub for live run envelopes."""

    def __init__(self) -> None:
        self._subs: dict[str, set[_Subscriber]] = {}
        self._total = 0

    def subscriber_count(self) -> int:
        return self._total

    def subscribe(self, run_id: str) -> _Subscriber:
        if self._total >= MAX_SUBSCRIBERS:
            raise RuntimeError("max_ws_subscribers_reached")
        sub = _Subscriber(run_id)
        self._subs.setdefault(run_id, set()).add(sub)
        self._total += 1
        return sub

    def unsubscribe(self, sub: _Subscriber) -> None:
        bucket = self._subs.get(sub.run_id)
        if bucket and sub in bucket:
            bucket.remove(sub)
            self._total = max(0, self._total - 1)
            if not bucket:
                self._subs.pop(sub.run_id, None)

    def publish(self, run_id: str, envelope: dict[str, Any]) -> None:
        """Non-blocking fan-out to subscribers; marks slow clients overflowed (close 1013)."""
        bucket = self._subs.get(run_id)
        if not bucket:
            return
        for sub in list(bucket):
            try:
                sub.queue.put_nowait(envelope)
            except asyncio.QueueFull:
                sub.overflowed = True


async def handle_run_ws(
    websocket: WebSocket,
    hub: WsHub,
    run_id: str,
    run_dir: Path,
    after_seq: int = 0,
) -> None:
    """Serve WS /ws/runs/{run_id}?after_seq=N with WAL backfill + live tail."""
    if not run_dir.exists():
        await websocket.close(code=4404, reason="run not found")
        return

    try:
        sub = hub.subscribe(run_id)
    except RuntimeError:
        await websocket.close(code=1013, reason="too many subscribers")
        return

    await websocket.accept()

    async def _recv_pings() -> None:
        try:
            while True:
                raw = await websocket.receive_text()
                try:
                    msg = json.loads(raw)
                except Exception:
                    continue
                if isinstance(msg, dict) and msg.get("control") == "ping":
                    await websocket.send_json({"control": "pong"})
        except (WebSocketDisconnect, Exception):
            pass

    recv_task = asyncio.create_task(_recv_pings())
    try:
        # Read WAL snapshot at subscribe time
        backfill = read_events(run_dir, after_seq=after_seq)
        all_existing = read_events(run_dir, after_seq=0)
        pre_seq = all_existing[-1]["seq"] if all_existing else 0

        await websocket.send_json({"control": "hello", "run_id": run_id, "last_seq": pre_seq})

        last_sent = after_seq
        terminal_status: str | None = None
        for ev in backfill:
            seq = int(ev["seq"])
            if seq > last_sent:
                await websocket.send_json(ev)
                last_sent = seq
                if ev.get("type") == "run_completed":
                    terminal_status = str(ev["data"].get("status", "completed"))

        # Check if run was already terminal before after_seq
        if terminal_status is None and all_existing and all_existing[-1].get("type") == "run_completed":
            terminal_status = str(all_existing[-1]["data"].get("status", "completed"))

        if terminal_status is not None:
            await websocket.send_json({"control": "end", "status": terminal_status, "last_seq": last_sent})
            await websocket.close(code=4000, reason="run terminal")
            return

        # Live streaming loop
        while True:
            if sub.overflowed:
                await websocket.close(code=1013, reason="slow consumer overflow")
                return
            try:
                ev = await asyncio.wait_for(sub.queue.get(), timeout=HEARTBEAT_INTERVAL_S)
            except asyncio.TimeoutError:
                await websocket.send_json({"control": "ping", "t_ms": 0})
                continue

            seq = int(ev["seq"])
            if seq <= last_sent:
                continue
            await websocket.send_json(ev)
            last_sent = seq
            if ev.get("type") == "run_completed":
                status = str(ev["data"].get("status", "completed"))
                await websocket.send_json({"control": "end", "status": status, "last_seq": last_sent})
                await websocket.close(code=4000, reason="run terminal")
                return
    except WebSocketDisconnect:
        pass
    finally:
        recv_task.cancel()
        hub.unsubscribe(sub)
