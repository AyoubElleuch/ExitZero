"""Print verified launch metrics directly from exported replay bundles."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    replays_dir = PROJECT_ROOT / "frontend" / "public" / "replays"
    idx_path = replays_dir / "index.json"
    if not idx_path.exists():
        print("No exported replays found in frontend/public/replays/index.json")
        return 1
    idx = json.loads(idx_path.read_text(encoding="utf-8"))
    print(f"ExitZero Verified Exported Replays ({len(idx.get('replays', []))}):")
    for r in idx.get("replays", []):
        wall_s = (r.get("wall_time_ms") or 0) / 1000.0
        sum_s = (r.get("sum_task_durations_ms") or 0) / 1000.0
        speedup = (sum_s / wall_s) if wall_s > 0 else 0.0
        print(
            f"  - {r['slug']} ({r['run_id']}): {r['executor_model']} | "
            f"{r['checks_passed']}/{r['check_count']} checks | {r['tasks_verified']}/{r['task_count']} tasks | "
            f"{wall_s:.2f}s wall ({speedup:.2f}x) | ${r['cost_usd']:.5f} | "
            f"retries={r['retries_used']} (rescued={r['retry_success_tasks']}) | "
            f"sha256={str(r.get('exported_events_sha256') or '')[:16]}..."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
