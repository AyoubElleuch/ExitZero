"""Minimal unit tests for pure Python RunState reducer and golden fixture parity."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.state import apply_event, fold_events, initial_state

GOLDEN_PATH = Path(__file__).resolve().parent / "fixtures" / "reducer_golden.json"


def test_golden_fixture_fold_and_counts() -> None:
    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    state = fold_events(golden["events"])
    assert state == golden["expected"]
    assert json.loads(json.dumps(state)) == state

    passed = sum(1 for c in state["checks"] if c["status"] == "passed")
    failed = sum(1 for c in state["checks"] if c["status"] == "failed")
    verified = sum(1 for t in state["tasks"].values() if t["verified"])
    assert passed == 67
    assert failed == 5
    assert verified == 1
    assert len(state["log"]) > 0


def test_idempotency_and_gap_detection() -> None:
    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    events = golden["events"]
    mid = len(events) // 2

    st = initial_state()
    for ev in events[:mid]:
        st = apply_event(st, ev)
    # Re-applying already-seen seq is a no-op
    st_dup = apply_event(st, events[0])
    assert st_dup == st

    # Skipping a seq raises ValueError
    with pytest.raises(ValueError):
        apply_event(st, events[mid + 1])


def test_fold_preserves_snapshot_semantics_and_sequence_checks() -> None:
    events = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))["events"]
    original = json.dumps(events)
    snapshot = initial_state()
    for event in events:
        before = json.dumps(snapshot)
        updated = apply_event(snapshot, event)
        assert json.dumps(snapshot) == before
        snapshot = updated
    assert fold_events(events[:5] + events[4:]) == snapshot
    assert json.dumps(events) == original
    with pytest.raises(ValueError, match="Non-contiguous"):
        fold_events(events[:5] + events[6:])
