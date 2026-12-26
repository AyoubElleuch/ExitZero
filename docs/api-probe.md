# ExitZero — API Smoke Probe Report

- **Timestamp (UTC):** `2026-12-26T18:03:09.052932+00:00`
- **Total probe spend:** `$0.000130` (cap `$0.50`)
- **Chosen default executor:** `deepseek/deepseek-v4.1-flash-1214:floor`

## Catalog Reachability

| Provider | Status | Latency (ms) | Models | K3.2 Flash Listed |
| --- | --- | --- | --- | --- |
| openrouter | 200 | 1148.5 | 458 | True |

## Completion Probes

| Model | Effort | Style | Status | Request ID | TTFT (ms) | Latency (ms) | Reasoning Tok | AST OK | Cost ($) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `deepseek/deepseek-v4.1-flash-1214:floor` | low | top_level | 200 | `gen-1798308192-mlyiqyjaTRHflxOmMyuj` | 594.9 | 736.8 | 24 | True | 0.000010 |
| `deepseek/deepseek-v4.1-flash-1214:floor` | high | top_level | 200 | `gen-1798308193-wo7UjuDp7bOlXfM87ZJJ` | 475.7 | 609.3 | 20 | True | 0.000009 |
| `deepseek/deepseek-v4.1-flash-1214:floor` | max | top_level | 200 | `gen-1798308193-NwnEvoLeHyvZU6M2ZCo1` | 509.3 | 778.3 | 52 | True | 0.000012 |

## 10-Way Burst Concurrency Probe

- **Model:** `deepseek/deepseek-v4.1-flash-1214:floor`
- **HTTP 200:** `10/10` · **HTTP 429:** `0/10`
- **Mean / Max latency:** `870.9 ms` / `1290.7 ms`
- **Recommended `concurrency_cap`:** `10`

## Launcher Flags Verified (P0-T3)

- **Windows primary:** `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe` (verified)
- **Windows fallback:** `C:\Program Files\Google\Chrome\Application\chrome.exe` (verified)
- **macOS / Linux support (planned in `scripts/start.mjs`):** auto-detect Chrome / Edge / Chromium binary (`google-chrome`, `chromium`, `microsoft-edge`, `/Applications/Google Chrome.app/...`, `/Applications/Microsoft Edge.app/...`) with fallback to system default browser (`open` / `xdg-open`).
- **Verified flags:** `--user-data-dir=<temp>/ez-app-profile --no-first-run --no-default-browser-check --app=<url> --window-size=1600,900 --window-position=60,30`
- **`default_concurrency_cap`:** `10` (10/10 HTTP 200 on 10-way burst, 0 HTTP 429, mean 870.9 ms)

## Phase 1 Real Headless Run (Gate G1 — P1-T8)

- **Run ID:** `20261226-181722-4b08`
- **Model:** `deepseek/deepseek-v4.1-flash-1214:floor` (`effort=low`, `lanes=10`, `concurrency=10`)
- **Result:** `68/72` checks passed · `17/18` tasks verified (`13` first-pass, `4` retry recoveries, `7` retries used) · `17/17` clean-room re-verified
- **Timing:** `46.38s` wall vs `245.91s` sum-of-tasks (`5.30x` speedup)
- **Cost & tokens:** `$0.00692` (`25` calls, `74,981` tokens, `3,584` cached)
- **Integrity:** `state == fold_events(events.jsonl)` verified, `events_sha256` prefix verified


