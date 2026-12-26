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
