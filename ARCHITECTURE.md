# ExitZero — Architecture & Technical Specification

Companion to [`PLAN.md`](./PLAN.md) (scope, HUD mapping, risks) and [`TASKS.md`](./TASKS.md) (execution order). Demo procedures live in [`DEMO.md`](./DEMO.md).

Every interface below is specified so implementation requires **no re-deciding architecture**. If a detail is marked *verify in Phase 0*, `config/models.json` carries the chosen value after `P0-T2` probes it — code paths read config, not hardcoded guesses.

---

## 1. Process Topology, Ports & Serving

### 1.1 Single-port production / launcher mode

```
┌───────────────────────────────────────────────────────────────────────────┐
│ Windows 10 host (local machine only)                                      │
│                                                                           │
│  msedge.exe --app=http://localhost:8741 --window-size=1600,900             │
│  (fallback: chrome.exe --app=...  → fallback: default browser)            │
│        │  HTTP / REST + static assets        WebSocket /ws/runs/{id}       │
│        ▼                                     ▼                            │
│  ┌────────────────────────────────────────────────────────────────────┐   │
│  │ ONE python process: uvicorn (127.0.0.1:8741)                        │   │
│  │  FastAPI app (backend/server.py)                                    │   │
│  │   ├── TrustedHostMiddleware (localhost, 127.0.0.1, testserver)      │   │
│  │   ├── OriginGuardMiddleware (POST + WS Origin allowlist)            │   │
│  │   ├── /api/*  REST routers (runs, config, providers, bench)         │   │
│  │   ├── /ws/*   WebSocket hub (WAL-backed replay + live fanout)       │   │
│  │   ├── EngineManager (1 active live run lock, cancel & shutdown)     │   │
│  │   └── StaticFiles + SPA catch-all → frontend/dist (no CORS needed)  │   │
│  └──────────────┬─────────────────────────────────────────────────────┘   │
│                 │ asyncio subprocess / threads                            │
│                 ▼                                                         │
│   runs/<run_id>/w/<task_id>/a<k>/solution.py + pristine test_solution.py   │
│   → sys.executable -m pytest  (Job Object: KILL_ON_JOB_CLOSE, 512MB cap)   │
└───────────────────────────────────────────────────────────────────────────┘
```

- **Host binding:** Strictly **`127.0.0.1` only**. Never bind Uvicorn to `0.0.0.0` (no `ALLOW_LAN` override — the local API executes generated code and is intentionally unauthenticated for local-only use).
- **Why one process / no CORS:** the frontend always calls relative URLs (`fetch('/api/...')`, `new WebSocket(.../ws/...)` on `location.host`). In production it is served by FastAPI itself. In dev it runs on `localhost:5173` and Vite proxies `/api` and `/ws` to `127.0.0.1:8741` — so requests remain same-origin from the browser's perspective and CORS headers are unnecessary.

### 1.2 Vite dev mode with HMR (`npm run dev`)

`frontend/vite.config.ts`:
```ts
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8741', changeOrigin: false },
      '/ws': { target: 'ws://127.0.0.1:8741', ws: true, changeOrigin: false },
    },
  },
  build: { outDir: 'dist', sourcemap: false, target: 'es2022' },
});
```
Note `changeOrigin: false` keeps `Host: localhost:5173`? Vite proxy with `changeOrigin: false` forwards original `Host` (`127.0.0.1:5173` or `localhost:5173`). Therefore `TrustedHostMiddleware` must also allow `localhost:5173` / `127.0.0.1:5173` via hostnames (`TrustedHostMiddleware` compares hostname without port — allowed hosts are `["localhost", "127.0.0.1", "testserver"]`, which covers both ports cleanly). `OriginGuard` allows origins `http://localhost:8741`, `http://127.0.0.1:8741` always, and `http://localhost:5173`, `http://127.0.0.1:5173` **only when `ENV=development`**.

### 1.3 SPA static mount on FastAPI

Mount API and WS routers **before** static routes. Do not mount `StaticFiles(html=True)` at `/` blindly if it shadows API 404s — implement:
- `app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")`
- `GET /` → `FileResponse(dist / "index.html")`
- Catch-all `GET /{full_path:path}`: if `full_path` starts with `api/` or `ws/`, raise 404; reject null bytes, drive letters (`:`), `..`, or symlinks, and enforce `candidate = (dist / full_path).resolve(); assert candidate.is_relative_to(dist.resolve())` (return 404 on traversal attempt — critical because in Python `pathlib`, `dist / "C:/.../.env"` discards `dist`!). Only if `candidate` is inside `dist.resolve()` and `candidate.is_file()` return `FileResponse(candidate)`; else return `FileResponse(dist / "index.html")` (SPA fallback).
- If `frontend/dist/index.html` does not exist, `/` returns a friendly JSON/HTML hint: `"Frontend not built yet. Run npm run build in frontend/ or start via start.bat."` (status 503) so `P2` never crashes cryptically.

---

## 2. Tech Stack Decisions & Constraints

| Layer | Choice | Why / constraints |
| --- | --- | --- |
| Backend language | Python 3.10.11 (`sys.executable`) | Matches preinstalled FastAPI/pytest/pywin32 stack; tests and runner are native Python. **Syntax limited to 3.10** (`X \| Y` unions OK, `match` OK, NO 3.12 `type X = ...`). |
| Web server | FastAPI `0.115.6` + Uvicorn `0.34.0` | Already installed and `TestClient` verified with `httpx 0.28.1`. |
| Async LLM HTTP | `httpx.AsyncClient` directly (`http2=False` default) | `openai` SDK is not installed; direct `httpx` gives exact control over SSE parsing, `reasoning_effort`, `max_tokens` vs `max_completion_tokens`, `usage.cost`, raw 400 error messages, and headers (`Retry-After`). One shared client per provider with connection pool `max_connections=32`. |
| Config / `.env` | `pydantic-settings` v2 `BaseSettings` (`env_file=".env"`, `extra="ignore"`) | Already installed — no `python-dotenv` needed. Secrets only read from env / `.env`, never logged or serialized into manifests. |
| Subprocess control | `subprocess.Popen` + `pywin32` Job Objects, blocking `communicate` in executor thread | Deterministic tree-kill via `TerminateJobObject`. `asyncio.create_subprocess_exec` on Windows races child spawning before Job assignment and complicates handle control; explicit `Popen` gives immediate Job assignment and clean thread draining. |
| Testing | `pytest` (root `pytest.ini` `testpaths = tests`), FastAPI `TestClient`, `httpx.MockTransport`, `psutil`; frontend `vitest run` | Root `pytest.ini` must isolate our unit tests from task-pack tests and sandboxes (see §3.1). |
| Frontend | React `18.3.x`, TypeScript `5.6+`, Vite `5/6` (lock exact via `package-lock.json` committed), Zustand `4/5` | Small, fast, deterministic. State updates flow outside React render via Zustand. |
| Styling | Plain CSS custom properties + grid/flex (hand-authored `tokens.css` + component CSS files) | Pixel-faithful hairline borders, `letter-spacing`, dot-matrix radial gradients, glow shadows. Zero Tailwind/config churn. |
| Fonts | `@fontsource/jetbrains-mono` and `@fontsource/space-grotesk` (npm, imported in `main.tsx`) | Bundled locally — works offline on localhost, no third-party font requests on public site. |
| Visuals | Inline SVG hexagons & icons; **one Canvas 2D** per dot-matrix panel and one `<canvas>` for bezier wires | Avoids SVG blur filter cost and DOM node storms at 60fps. |

`requirements.txt` (pinned to verified installed versions):
```
fastapi==0.115.6
uvicorn==0.34.0
pydantic==2.13.3
pydantic-settings==2.14.0
httpx==0.28.1
pytest==8.3.4
psutil==5.9.8
pywin32==306; sys_platform == "win32"
rich==14.3.3
scikit-learn==1.4.1.post1
joblib
```
(`scikit-learn` and `joblib` already present via sklearn; kept in file only if router stretch or used by nothing in core — **core imports must never import sklearn at startup**. If clean minimal core install is preferred, put `scikit-learn` in `requirements-dev-router.txt`. Recommended: core `requirements.txt` excludes `scikit-learn`; `requirements-router.txt` adds it for `P5-T5`.)

`pytest.ini` at repo root (**critical so `python -m pytest` never collects task-pack tests or sandboxes**):
```ini
[pytest]
testpaths = tests
norecursedirs = runs frontend node_modules .venv tasks dist dist-static public
addopts = -p no:cacheprovider
```

---

## 3. Repository & On-Disk Layout

### 3.1 Source tree

```
ExitZero/
├── PLAN.md / ARCHITECTURE.md / TASKS.md / DEMO.md / README.md / LICENSE
├── .env.example                  # committed (placeholder values only)
├── .env                          # gitignored — real keys
├── .gitignore                    # .env, runs/, .venv/, node_modules/, dist/, dist-static/, *.pyc, assets/recordings/
├── pytest.ini
├── requirements.txt
├── package.json                  # root scripts: start, dev, build, test, export
├── start.bat / start.ps1 / stop.bat
├── config/
│   ├── models.json               # provider profiles + model param rules + fallback model IDs
│   └── pricing_fallback.json     # verified 2026-12-26 prices/context windows snapshot
├── tasks/
│   └── core-72/
│       ├── pack.json             # pack_id, version, title, ordered list of 18 task_ids, test_count: 72
│       └── <task_id>/            # 18 dirs (§4.2)
│           ├── spec.json
│           ├── test_solution.py  # 4 named tests; imports `from solution import ...`
│           └── solution_ref.py   # reference solution (never sent to model! validate prompt leakage in tests)
│           └── buggy_ref.py      # (optional negative control for tests) — or stored in tests/fixtures/ instead
├── backend/
│   ├── __init__.py
│   ├── config.py                 # Settings (pydantic-settings), path constants, .env loading
│   ├── models_cfg.py             # load config/models.json, OpenRouter live pricing fetch + fallback merge
│   ├── events.py                 # Pydantic v2 event models + discriminated union + validation
│   ├── recorder.py               # WAL JSONL writer (lock, seq, monotonic t_ms, flush, events_sha256)
│   ├── state.py                  # pure Python RunState reducer apply_event(state, event) -> state
│   ├── pack.py                   # load/validate pack, spec schema, expected test nodeids, pack_hash
│   ├── guard.py                  # AST import/call/attribute guard
│   ├── sandbox.py                # Job Objects, clean env, pristine tests copy, pytest exec, JUnit XML parse
│   ├── llm.py                    # httpx async client, SSE stream, retries/AIMD, param fallback, pricing cost
│   ├── extract.py                # code fence / JSON / raw code extraction + AST syntax check
│   ├── prompts.py                # system + generation + repair prompt builders (pure functions)
│   ├── planner.py                # historical-duration LPT queue ordering from prior runs
│   ├── engine.py                 # RunEngine: stages, 10 lane tasks, attempt loop, review stage, budget guard
│   ├── inspectors.py             # build_overview_inspector(), build_task_inspector(), build_bench_summary()
│   ├── scrub.py                  # recursive scrub + canary audit (fail-closed)
│   ├── export.py                 # static replay bundle exporter + index.json + bench.json + hash checks
│   ├── manager.py                # EngineManager: active run singleton, run locks, cancellation, shutdown
│   ├── ws.py                     # WebSocket hub (after_seq backfill, bounded queues, close codes)
│   ├── server.py                 # FastAPI factory, middleware, REST routes, static mount, lifespan
│   └── cli.py                    # `python -m backend.cli <smoke|verify-pack|run|list|export>`
├── scripts/
│   ├── smoke_api.py              # Phase 0 standalone API probe (also exposed via cli smoke)
│   ├── start.mjs                 # build-if-needed + spawn uvicorn + health poll + --app= browser launch
│   ├── dev.mjs                   # spawn uvicorn (--reload) + vite dev together
│   ├── stop.mjs                  # stop backend via PID file (taskkill /PID /T /F)
│   ├── check_public_tree.py      # scan git-tracked files for secrets/local paths/usernames
│   ├── pick_hero.py              # rank recorded runs by pre-declared drama & legibility criteria
│   ├── race_suite.py             # run n heats per model for bench + optional 1-lane baselines
│   └── launch_facts.py           # print verified post metrics + check post drafts for placeholders/char length
├── tests/
│   ├── fixtures/
│   │   ├── reducer_golden.json   # { events: [...], expected: RunState } shared by pytest AND Vitest
│   │   └── sample_inspector.json # canonical task inspector JSON for frontend tests
│   ├── test_events.py / test_recorder.py / test_state.py / test_pack.py
│   ├── test_guard.py / test_sandbox.py / test_llm.py / test_engine_mock.py
│   ├── test_api_rest.py / test_ws.py / test_inspectors.py / test_scrub_export.py
├── frontend/
│   ├── package.json / package-lock.json / tsconfig.json / vite.config.ts / index.html
│   ├── public/
│   │   ├── _redirects            # `/* /index.html 200` (Cloudflare Pages)
│   │   ├── _headers              # asset caching headers for Cloudflare Pages
│   │   └── replays/              # committed curated public bundles ONLY (exported & scrubbed)
│   │       ├── index.json
│   │       ├── bench.json
│   │       ├── site-config.json  # StaticFileSource.getConfig() (models/pricing/pack/defaults)
│   │       └── <slug>/
│   │           ├── manifest.json
│   │           ├── events.jsonl
│   │           ├── overview.json
│   │           └── tasks/<task_id>.json
│   └── src/
│       ├── main.tsx / App.tsx / config.ts
│       ├── transport/
│       │   ├── types.ts          # DataSource, LiveDataSource, RunSummary, BenchData, inspector types
│       │   ├── LiveApiSource.ts  # REST + WS live stream
│       │   └── StaticFileSource.ts # static /replays JSON+JSONL with in-memory cache
│       ├── state/
│       │   ├── types.ts          # RunState, CheckState, LaneState, LogEntry, etc.
│       │   ├── reducer.ts        # applyEvent(state, event): RunState (mirrors backend/state.py)
│       │   ├── selectors.ts      # memoized selectors: hud KPIs, bench, telemetry grid, ticker
│       │   └── store.ts          # Zustand store + throttled rAF event batching
│       ├── replay/
│       │   ├── ReplayEngine.ts   # ReplayClock: play/pause/speed/fit/seek/nextRetry
│       │   └── controller.ts     # orchestrates Live vs Replay lifecycle & URL query sync
│       ├── components/           # Header, StagePill, ModeBadge, OrchestratorPanel, ModelPanel,
│       │                         # PricePanel, SurfacesPanel, WorkerLanes, WireCanvas, HexGrid,
│       │                         # AssemblePanel, VerifyPanel, TokensPanel, RunLogPanel, BenchPanel,
│       │                         # MeterPanel, CommandBar, Ticker, InspectorDrawer, ReplayBar,
│       │                         # RunLocallyModal, StageFrame
│       ├── pages/
│       │   ├── DebugPage.tsx      # /debug minimal diagnostics (built in P2, kept permanently)
│       │   └── PreviewPage.tsx    # /hud-preview drives HUD from golden fixture locally (dev aid)
│       ├── utils/                # pythonHighlight.ts (tiny tokenizer), format.ts, commands.ts
│       └── styles/               # tokens.css, layout.css, hud.css, inspector.css
├── runs/                         # gitignored — local raw runs (never committed)
└── assets/recordings/            # gitignored — raw OBS captures
```

### 3.2 Run directory layout (`runs/<run_id>/`)

`run_id` format: `YYYYMMDD-HHMMSS-<4 lowercase hex>` e.g. `20261226-143012-a7f2` (19 chars → keeps Windows paths short).

```
runs/<run_id>/
├── manifest.json                 # written at start, updated on completion (atomic replace via .tmp)
├── events.jsonl                  # append-only WAL; 1 JSON object per line, UTF-8, trailing \n
├── summary.json                  # written at run end (and every 5s checkpoint): RunState JSON from reducer
├── sandbox/                      # per-attempt working dirs, short names to stay < MAX_PATH
│   └── <task_id>/a<k>/           # e.g. runs/20261226-143012-a7f2/sandbox/semver_range/a1
│       ├── pytest.ini            # "[pytest]\n" (isolates from root config)
│       ├── test_solution.py      # pristine copy from tasks/core-72/<task_id>/test_solution.py
│       ├── solution.py           # ONLY file model controls
│       ├── tmp/                  # TMP / TEMP / basetemp target inside sandbox
│       ├── report.xml            # JUnit XML from --junitxml=report.xml (if process exited cleanly enough)
│       └── output.txt            # merged stdout+stderr captured from subprocess pipe
└── artifacts/                    # durable inspector artifacts (survive any sandbox cleanup)
    ├── tasks/<task_id>/spec.json # copy of spec (public-safe: description, tag, signature)
    └── tasks/<task_id>/attempt_<k>/
        ├── code.py               # extracted candidate code (<=32 KB)
        ├── prompt.txt            # exact user prompt sent (<=24 KB stored, truncation marker if needed)
        ├── raw_response.txt      # raw message.content (<=32 KB stored)
        ├── pytest_output.txt     # combined stdout/stderr (<=24 KB head+tail stored with marker)
        ├── checks.json           # [{nodeid, name, outcome, duration_ms, message}] parsed from JUnit (or guard result)
        └── meta.json             # attempt metadata (schema in §9.2)
    └── review/<task_id>.json     # clean-room re-verification: exit_code, timed_out, checks[], duration_ms, output
    └── llm/<call_id>.json        # per LLM call detail: params sent (NO headers/keys), usage, cost, latency, ttft, request id
```

Notes:
- Do **not** delete `sandbox/` at run end — keep it locally for forensic debugging (`runs/` is gitignored and excluded from export). Export reads from `artifacts/` only.
- `meta.json` never contains `env` dicts or HTTP headers. Only allowlisted fields (schema §9.2).

### 3.3 `manifest.json` schema

```json
{
  "schema_version": 1,
  "run_id": "20261226-143012-a7f2",
  "pack_id": "core-72",
  "pack_version": "1.0.0",
  "pack_hash": "sha256:...",
  "status": "running",
  "started_at": "2026-12-26T14:30:12.104Z",
  "ended_at": null,
  "wall_time_ms": null,
  "models": {
    "executor": "moonshotai/kimi-k3.2-flash",
    "orchestrator": null
  },
  "config": {
    "lane_count": 10,
    "concurrency_cap": 10,
    "effort": "low",
    "max_output_tokens": 4096,
    "budget_usd": 2.0,
    "max_attempts": 3,
    "pytest_timeout_s": 15.0,
    "llm_review": false,
    "cache_ttl": "5m",
    "prompt_options": { "spec": true, "sig": true, "trace": true }
  },
  "pricing_snapshot": {
    "moonshotai/kimi-k3.2-flash": {
      "input_per_m": 0.3, "output_per_m": 1.2,
      "cache_read_per_m": 0.006, "cache_write_per_m": null,
      "context_length": 1048576, "source": "openrouter_live"
    }
  },
  "runner": { "platform": "win32", "python_version": "3.10.11", "pytest_version": "8.3.4" },
  "baseline_run_id": null,
  "totals": null,
  "provenance": {
    "events_sha256_raw_prefix": null,
    "exported_events_sha256": null,
    "exporter_version": null,
    "scrubbed_for_public": false
  }
}
```

---

## 4. Task Pack Specification (`core-72`)

### 4.1 `pack.json`

```json
{
  "pack_id": "core-72",
  "version": "1.0.0",
  "title": "Core 72 — stdlib systems & parsing",
  "check_count": 72,
  "tasks": ["token_bucket", "sliding_window", "ttl_kv", "lru_ttl", "csv_nested", "cron_next",
            "expr_eval", "topo_sort", "intervals", "retry_policy", "json_patch", "semver",
            "fsm", "md_table", "mvcc_kv", "bloom", "haversine", "config_merge"]
}
```
`pack_hash` = SHA-256 of canonical JSON of all `spec.json` + `test_solution.py` bytes in `pack.json` task order (so any test or spec edit changes `pack_hash` and prevents comparing incompatible baselines/bench runs! Bench and baseline matching always filter by `pack_hash`).

### 4.2 Per-task `spec.json` schema

```json
{
  "task_id": "token_bucket",
  "title": "Token bucket rate limiter",
  "tag": "RATE-LIMIT",
  "difficulty": 1,
  "entry_file": "solution.py",
  "signature": "class TokenBucket:\n    def __init__(self, rate: float, capacity: float) -> None: ...\n    def allow(self, tokens: float = 1.0, now: float | None = None) -> bool: ...",
  "prompt": "Implement ... (exact behavioral contract incl. boundary inequalities, rounding rules, and exceptions)...",
  "test_names": [
    "test_basic_burst_and_refill",
    "test_fractional_accumulation",
    "test_capacity_ceiling",
    "test_time_regression_safety"
  ],
  "pytest_timeout_s": 15.0
}
```
**Critical authoring rules for all 18 specs:**
1. `prompt` must specify boundary inequalities (`<` vs `<=`, `now >= expires_at` vs `>`), exception types (`ValueError`/`KeyError`), ordering, mutation semantics, and rounding precision explicitly — no ambiguous "standard behavior" wording that makes tests unfair. Ambiguity causes fake "model failed" noise.
2. `test_names` are the exact 4 top-level `def test_...(…)` function names in `test_solution.py` (no parametrization — exactly 4 JUnit `<testcase>` items per suite so 18×4=72 always holds; parametrized IDs would break exact nodeid matching). Tests verify `ast` count == 4 in `pack.py` validator.
3. Expected nodeids in JUnit: `<classname>.<name>` — parse JUnit `<testcase name="..." classname="...">` and match on `name` (function name) against `spec.test_names` because `classname` may be `test_solution` or include module path depending on rootdir. Validate **the set of testcase `name`s == set(spec.test_names) and len == 4**. Each test must be non-parametrized so `name` is exact function name (no `[...]` suffixes).
4. Tests only use Python stdlib + `pytest`. Total runtime per test suite <100ms when correct (avoid real sleeps — pass `now: float` timestamps into APIs!). Never use wall-clock `time.time()` assertions in tests (pass fake clock timestamps explicitly) — this makes tests 100% deterministic and instant.

### 4.3 The 18 tasks & difficulty weights (all pure stdlib, no network/files)

| # | `task_id` | Tag pill | Difficulty (LPT prior 1–5) | Edge cases that cause *genuine* R1 failures |
| --- | --- | --- | --- | --- |
| 1 | `token_bucket` | `RATE-LIMIT` | 2 | fractional refill precision, capacity cap, non-decreasing timestamp clamp, `tokens <= available` |
| 2 | `sliding_window` | `SLIDING-WIN` | 2 | cutoff `timestamp <= now - window_s` expired (strict), per-key isolation |
| 3 | `ttl_kv` | `TTL-STORE` | 1 | `now >= expires_at` expired at exact boundary, `ttl=0` immediate expiry, idempotent delete |
| 4 | `lru_ttl` | `LRU-TTL` | 4 | expired entries don't consume capacity & aren't returned; `get` refreshes recency; overwrite moves to MRU |
| 5 | `csv_nested` | `CSV→JSON` | 3 | RFC-style quoted commas, `""` escaped quotes (use stdlib `csv` allowed in guard), nested `a.b` keys, ragged row policy specified |
| 6 | `cron_next` | `CRON` | 5 | restricted fields subset (`*`, `*/n`, `a-b`, `a,b`, ints for minute/hour/dow; full month/day semantics explicitly specified in prompt), DOM/DOW OR rule explicitly stated, strictly-after `dt` |
| 7 | `expr_eval` | `CALC` | 3 | `**` right-associative (`2**3**2 = 512`), unary minus vs power precedence explicitly specified (`-2**2 = -4`), negative floor division `-7//2 = -4` (`//` is floor not trunc — tell model to match Python `//`), `ValueError` on `/0` & syntax error; **no `eval`** (banned by AST guard) |
| 8 | `topo_sort` | `DAG-SORT` | 2 | lexicographically smallest ready node first (`heapq`), duplicate edges ignored, cycle → `ValueError`, isolated nodes |
| 9 | `intervals` | `INTERVALS` | 2 | `touch=False` vs `touch=True` merge semantics on `[1,2],[2,3]`, unsorted/nested intervals, point intervals |
| 10 | `retry_policy` | `BACKOFF` | 2 | full jitter `uniform(0, min(cap, base*2**attempt))` using passed `random.Random` instance, `retry_after` override cap rules explicitly specified, `attempt` 0-indexed |
| 11 | `json_patch` | `JSON-PATCH` | 4 | JSON Pointer `~1`→`/`, `~0`→`~` (unescape order: `~1` then `~0`? Standard RFC 6901: transform `~1` to `/` and `~0` to `~` — specify unescape `~1` first then `~0` explicitly as RFC 6901 requires evaluating `~1` then `~0`), array `-` append on `add` only, sequential ops see earlier index shifts, `replace`/`remove` missing path raises `KeyError`, input deep-copied not mutated |
| 12 | `semver` | `SEMVER` | 4 | leading zeros rejected (`01.0.0` → `ValueError`), caret `^0.2.3` locks minor (`>=0.2.3 <0.3.0`) vs `^0.0.3` locks patch (`<0.0.4`) vs `^1.2.3` (`<2.0.0`), tilde `~1.2` / `~1.2.3` rules explicitly specified |
| 13 | `fsm` | `FSM` | 2 | specific transition beats wildcard `"*"`, `on_invalid="raise"` raises `ValueError` vs `"ignore"` stays in state, transition trace list returned |
| 14 | `md_table` | `MD-TABLE` | 3 | escaped `\|` inside cells vs column separators, alignment row `:---`, `:---:`, `---:` parsing (minimum 3 dashes or 1? Specify exact regex rule in prompt!), ragged data rows padded with `""`, extra cells truncated |
| 15 | `mvcc_kv` | `MVCC-STORE` | 3 | monotonically increasing integer revision per `put`, `get(key, rev)` snapshot ≤ rev, `scan(prefix, rev)` excludes keys first written after rev, sorted key output |
| 16 | `bloom` | `BLOOM-FILTER` | 2 | double hashing `h1 + i*h2` mod `m` via `hashlib.sha256` (no `hash()` which is salted per process!), deterministic positions, no false negatives, FPR formula monotonic |
| 17 | `haversine` | `GEO-HAV` | 3 | antimeridian wrap (`179.9` to `-179.9` short arc), Earth radius constant fixed to `6371.0088` km stated in spec, inclusive `<= radius_km` boundary with epsilon rule stated, input-order greedy clustering |
| 18 | `config_merge` | `CONFIG-MERGE` | 3 | deep dict merge without mutating inputs, list policy `replace` vs `extend`, delete sentinel explicit string key policy (`{"__delete__": true}` — simple JSON-safe rule specified), `get_path` dotted numeric list indices |

All 18 use only modules in the AST guard allowlist (`math`, `csv`, `re`, `json`, `hashlib`, `datetime`, `collections`, `heapq`, `bisect`, `copy`, `itertools`, `functools`, `typing`, `dataclasses`, `decimal`, `statistics`, `string`, `enum`).

---

## 5. Domain State Machine & Reducer Rules

### 5.1 Run stages (top-level `stage` field on every event envelope)

| Stage | Entered by | Exit condition / next event |
| --- | --- | --- |
| `live` | `run_started` (`stage: "live"`) | Planner runs (<50ms) then `stage_changed` → `spawn` |
| `spawn` | `stage_changed {stage: "spawn"}` | `plan_created` emitted, 10× `worker_spawned`, initial `task_assigned` ×min(10,18), then `stage_changed` → `run` |
| `run` | `stage_changed {stage: "run"}` | All 18 tasks terminal (`task_finished` ×18) or `budget_exceeded` or cancel → `stage_changed` → `review` (skipped → `done` only on cancel) |
| `review` | `stage_changed {stage: "review"}` + `review_started` | Clean-room review runs for all `verified` tasks (and optionally max-pass best attempt record for failed ones) + optional orchestrator triage → `review_completed` → `stage_changed` → `done` |
| `done` | `stage_changed {stage: "done"}` immediately followed by `run_completed` | Terminal — no more events for this run |
| (`cancelled`) | `run_completed` with `data.status = "cancelled"` (emitted directly from whatever stage it was in; stage pill renders `cancelled` because `status != "completed"`) | Terminal |

For reducer simplicity: `run_started` sets `state.stage = "live"`. `stage_changed` sets `state.stage = data.stage`. `run_completed` sets `state.stage = (data.status === "completed" ? "done" : data.status)` and `state.status = data.status` (`completed`/`cancelled`/`failed`) plus all final timing fields. Header `StagePill` highlights `data.stage` from last `stage_changed`, shows `done` only when `state.status === "completed"` (and renders red `CANCELLED` / `ERROR` badge instead when `status` is `cancelled`/`failed`).

### 5.2 Lane status priority (row right-side label: `queued`, `● running`, `done`, `failed`)

Reducer tracks `lanes[10]` with fields:
`lane_id`, `index`, `status` (`"queued" | "running" | "done" | "failed"`), `phase` (`"idle" | "generating" | "testing" | "repairing" | "reviewing"`), `current_task_id` (string|null), `attempt` (int 0..3), `completed_tasks` (string[]), `failed_tasks` (string[]), `last_task_verified` (bool|null), `subcaption` (string).

Transitions inside `applyEvent`:
- `worker_spawned`: create lane `{status: "queued", phase: "idle", current_task_id: null, attempt: 0, ...}`.
- `task_assigned`: set `current_task_id = data.task_id`, `status = "running"`, `attempt = 0`, `phase = "generating"`, `subcaption = "R1 gen"`.
- `worker_status` for a lane: apply explicit `status` and `phase` sent by engine (engine is authoritative for `queued` during upstream semaphore wait: when lane calls LLM and fails to acquire concurrency semaphore immediately, engine emits `worker_status {status: "queued", phase: "generating", detail: "waiting upstream slot"}` then `worker_status {status: "running", phase: "generating"}` once acquired). Reducer simply trusts `worker_status` fields — **one place computes lane status (engine), reducer mirrors it**, so live & replay are trivially identical. Define engine rules in §6.2.
- `pytest_finished` for lane's current task: `phase` remains until `worker_status` emitted.
- `task_finished`:
  - append `task_id` to `completed_tasks` (or `failed_tasks` if `!verified`).
  - set `last_task_verified = data.verified`.
  - Lane does NOT self-assign next task in reducer — engine emits next `task_assigned` (or `worker_status` with `status: "done"` if lane is retiring). On `task_finished` when lane has no next assignment yet: set `status = data.verified ? "done" : "failed"` only temporarily until engine's immediate next event (`task_assigned` or `worker_status`). To avoid UI flicker between two sequential JSONL lines milliseconds apart: **engine emits `worker_status` explicitly for `done`/`failed` retirement and never emits transient `done` between tasks** — between tasks, engine emits next `task_assigned` right after `task_finished` and `task_finished` reducer leaves `lane.status = "running"` (unless engine already marked retiring via a preceding `worker_retired` — simplest: add explicit boolean `lane_retired` or let engine emit `worker_status` with `status: "done"` when queue empty). Decision: `task_finished` reducer only updates `completed_tasks`/`failed_tasks` and sets `current_task_id = null`, `phase = "idle"`; **row `status` is set ONLY by `worker_spawned`, `task_assigned`, `worker_status`**. Engine emits `worker_status {status: "done"}` or `{status: "failed"}` when a lane pulls from an empty queue (using `last_task_verified` to choose `failed` vs `done`), and `worker_status {status: "queued"}` while blocked on LLM concurrency semaphore. Deterministic, flicker-free, and trivially mirrored in TS.

### 5.3 Check (hexagon) state rules

`checks` is an array of **72** entries initialized at `run_started` from `pack` metadata embedded in `run_started` payload (`check_index`, `task_id`, `test_name`, `tag`) in deterministic order (`pack.tasks` order, then `spec.test_names` order).

Each `CheckState` (all keys always present in Python & TS — never omit optional keys):
```ts
{
  index: number; task_id: string; test_name: string; tag: string;
  status: 'pending' | 'testing' | 'passed' | 'failed';
  outcome: string | null;        // 'passed' | 'failed' | 'error' | 'skipped' | 'timeout' | 'syntax_error' | 'guard_rejected' | 'collection_error' | 'llm_error' | 'budget_exceeded' | 'cancelled'
  attempt: number;               // attempt number that produced current status (0 if pending)
  suite: 'attempt' | 'review' | null;
  worker_id: string | null;
  duration_ms: number;
  message: string | null;        // short 1-line failure summary (scrubbed at export)
  pytest_exit_code: number | null;
}
```
Transitions:
- `run_started`: initialize all 72 to `status: "pending"`, `outcome: null`, `attempt: 0`, `suite: null`, `worker_id: null`, `duration_ms: 0`, `message: null`, `pytest_exit_code: null` (from `run_started.data.tasks` ordered `test_names` → 72 items, `check_index = task_pos*4 + j`).
- `check_started` (`tests` list of `{check_index, test_name}`, `suite`): for each entry resolve target by matching `test_name` among this `task_id`'s 4 checks (verify `check_index` matches if present; if inconsistent prefer `test_name` match) and set `status = "testing"`, `suite = data.suite`, `worker_id = data.worker_id`, `attempt = data.attempt` (leave `outcome` untouched until result arrives — UI renders pulsing blue ring around dim outline while `status === 'testing'`). Engine guarantees exactly one terminal `check_passed` or `check_failed` per check in a started check batch, even on timeout/crash/guard rejection (no unresolved `testing` left at run end — enforced by engine invariant test).
- `checks_passed` count = `checks.filter(c => c.status === 'passed').length` — counted strictly from current statuses (`testing` counts 0 so during clean-room review you genuinely see checks light up again as verified!).
- `check_passed`: sets `status: "passed"`, `outcome: "passed"`, `attempt`, `suite`, `worker_id`, `duration_ms`, `message: null`.
- `check_failed`: sets `status: "failed"`, `outcome: data.reason` (`assertion`, `error`, `timeout`, `syntax_error`, `guard_rejected`, `llm_error`, `skipped`, `budget_exceeded`), `attempt`, `suite`, `worker_id`, `duration_ms`, `message: data.message`.
- Engine invariant (**tested in `tests/test_engine_mock.py`**): at `run_completed`, zero checks have `status === "pending"` or `"testing"`. Every check has been resolved by a real result event (`attempt` or `review` suite). Budget-exceeded / cancelled remaining checks get `check_failed` with `reason: "budget_exceeded"` or `"cancelled"` (on cancel, hexes of never-run tasks become failed reason `"cancelled"` so UI shows exact verified vs not-verified — or keep `cancelled` checks as `status: "failed", outcome: "cancelled"` — yes, uniform resolution invariant holds for all non-running terminal states; document tooltip clearly).

### 5.4 Derived counters & fields in `RunState`

`RunState` (identical field names snake_case in Python `summary.json` and camelCase or snake_case in TS — **use snake_case field names in BOTH `RunState` JSON and TS interface** so `summary.json` can be JSON.parsed directly into TS `RunState` without key-mapping bugs! This avoids a whole class of parity bugs. Use snake_case for all cross-wire JSON types (`RunState`, events, inspector payloads, manifest); only internal React component props use camelCase if desired — keep `RunState` strictly snake_case).

Fields in `RunState`:
- `run_id`, `status` (`"running" | "completed" | "cancelled" | "failed"`), `stage` (`"live"|"spawn"|"run"|"review"|"done"|"cancelled"|"failed"`), `last_seq` (int), `t_ms` (int, latest applied event `t_ms`).
- `config` (echo from `run_started`: `lane_count`, `concurrency_cap`, `effort`, `max_output_tokens`, `budget_usd`, `models`, `prompt_options`, `cache_ttl`).
- `check_count` (72), `task_count` (18).
- `tasks`: dict `task_id -> { task_id, title, tag, status: "queued"|"running"|"verified"|"failed"|"cancelled", verified: bool, attempts_used: int, current_attempt: int, last_passed_count: int, total_cost_usd: float, total_tokens: int, started_t_ms: int|null, ended_t_ms: int|null, duration_ms: int|null, worker_id: string|null }`.
  - `duration_ms` = `ended_t_ms - started_t_ms` (wall span of task from first `task_assigned` until `task_finished`, **including LLM generation and pytest time**, excluding time sitting in global queue — exact per-task elapsed work time).
- `checks`: `CheckState[72]`.
- `lanes`: `LaneState[]` (10 entries once spawned; initialized as 10 dim placeholders at `run_started` so HUD rows render immediately).
- `attempts`: dict `"<task_id>:<k>"` → `{ task_id, attempt, worker_id, started_t_ms, ended_t_ms, status: "generating"|"testing"|"passed"|"failed", passed_count: int, failed_count: int, cost_usd: float, input_tokens: int, output_tokens: int, duration_ms: int|null, call_ids: string[] }`.
- `cost`: `{ cost_usd_total: number, cost_by_model: Record<string, number>, tokens: { input: number, output: number, cached_input: number, reasoning: number, total: number }, llm_calls: number, exact_cost_ratio: number, budget_usd: number }` — **overwritten** from `cost_updated.data` (never incremented client-side!).
- `wall_time_ms` (number|null), `sum_task_durations_ms` (computed from `tasks` when tasks terminal), `speedup_vs_sum` (`sum_task_durations_ms / wall_time_ms` when `status === "completed"`).
- `review`: `{ active: bool, clean_room_ok: number, total_reviewed: number, total_to_review: number, orchestrator_summary: string|null, root_causes: Array<{task_id: string, summary: string}>, duration_ms: number|null }`, plus `review_by_task: Record<string, {ok: boolean, passed: number, duration_ms: number}>` updated on `review_task_result`.
- `lane_segments`: `Record<string, Array<{from_t_ms: number, to_t_ms: number|null, phase: string, status: string}>>` — maintained inside `applyEvent` on every `worker_spawned` / `task_assigned` / `worker_status` / `task_finished` for that lane: close last open segment at `event.t_ms` (`to_t_ms = event.t_ms`) and open new segment `{from_t_ms: event.t_ms, to_t_ms: null, phase, status}`. At `run_completed`, close all open segments at `run_completed.t_ms`. This makes the 10×48 telemetry dot-matrix **100% deterministic under arbitrary seek `t`** (render bucket `b` using segment containing timestamp `b/48 * horizon_ms`).
- `active_calls`: `Record<string, {call_id: string, worker_id: string | null, task_id: string | null, attempt: number, purpose: string, model: string, started_t_ms: number, streamed_chars: number}>` — populated on `llm_call_started`, updated on `worker_progress`, deleted on `llm_call_finished`. Wire animation reads `active_calls` (in-flight real requests) — under seek it is exact.
- `recent_calls`: array of up to 96 completed call summaries (append on `llm_call_finished`, keep last 96 via slice) — each `{ call_id, worker_id: string|null, task_id: string|null, attempt, purpose, model, ok: boolean, output_tokens: number, cost_usd: number, latency_ms: number, started_t_ms: number, ended_t_ms: number }` (`ended_t_ms` = envelope `t_ms`). Feeds `TokensPanel` dot-matrix & hover tooltips purely from local `RunState`.
- `plan`: object or `null` — set to `plan_created.data` on `plan_created`, `null` initially. Feeds Inspector Overview `plan` display deterministically at any replay timestamp.
- `totals`: object or `null` — `null` until `run_completed`, then `run_completed.data` (all final KPIs read from `totals` once `status !== 'running'`, and live state otherwise).
- `log`: `LogEntry[]` (last 300 entries) and `ticker`: `TickerItem[]` (last 20 items) — **appended inside `applyEvent`** for designated event types via pure `formatLogLine(event)` and `formatTickerItem(event)` functions mirrored in Python and TS (golden fixture tests assert `log` strings match byte-for-byte!). Python `backend/state.py` has `format_log_line(ev)` with identical formatting rules (test golden fixture includes `log` and `ticker` arrays).

`summary.json` = exact `json.dumps(to_dict(state))` produced by folding all events through `backend/state.py`. **Cold-load & reconnect rule (race-free by construction):** clients always hydrate `RunState` by folding events via REST `GET /api/runs/{id}/events?after_seq=0` through `applyEvent` (<5 ms for ~1,000 events). `summary.json` is used for fast server-side bench/run-list cards, CLI summaries, and parity tests — never as a partial client snapshot mixed with a concurrent live stream (which would risk missing events between snapshot and WS subscribe). `GET /api/runs/{id}` returns `manifest` + `summary` for dashboard cards only.

---

## 6. Engine Design (`backend/engine.py`)

### 6.1 Concurrency primitives

- One `RunEngine` instance per run, executed as a single `asyncio.Task` spawned by `EngineManager`.
- `lanes`: `lane_count` (default 10) coroutines started via `asyncio.create_task(lane_loop(i))` after `spawn` stage.
- `task_queue`: `asyncio.Queue[str]` pre-loaded with 18 `task_id`s in planner order.
- `llm_semaphore`: AIMD-aware dynamic limiter (§8.3) shared across lanes (`asyncio.Condition` + in-flight counter so limit can shrink/grow dynamically on 429s — cleaner than fixed `asyncio.Semaphore` for AIMD: `acquire()` loops `async with cond: while in_flight >= current_limit: await cond.wait()`).
- `cancel_event`: `asyncio.Event`. Checked before every task pickup, before every LLM call, during retry sleeps; on cancel, `lane_loop` exits promptly and `cancel` hook in sandbox runner calls `TerminateJobObject` on any in-flight pytest processes (track active `AttemptRunner` handles in a run-scoped set guarded by a `threading.Lock` since executor threads run concurrently).
- `emit(event_type, data, stage=None)` coroutine: serialized by `asyncio.Lock` in `RunRecorder`; computes `seq` (previous+1) and `t_ms` (`max(prev_t_ms, int((time.monotonic() - t0) * 1000))`), validates via Pydantic model, writes JSON line + `flush()` to `events.jsonl`, appends to in-memory `events` list, then notifies WebSocket hub listeners (`hub.publish(run_id, envelope)` — synchronous non-blocking put into per-subscriber queues). **WAL-first: disk write completes before any WebSocket client can receive the event.**
- State reducer (`backend/state.py`) is also fed every emitted event in `emit()` so engine maintains `self.state: RunState` incrementally and writes `summary.json` every 5 seconds (throttled checkpoint, atomic `.tmp` rename) and at `run_completed`.

### 6.2 Lane loop pseudocode

```python
async def lane_loop(lane_idx: int):
    lane_id = f"exec-{lane_idx + 1:02d}"
    await emit("worker_spawned", {"worker_id": lane_id, "lane_index": lane_idx,
                                  "model": cfg.models.executor, "effort": cfg.effort})
    while not cancel_event.is_set():
        try:
            task_id = task_queue.get_nowait()
        except asyncio.QueueEmpty:
            last_ok = find_lane(state.lanes, lane_id).last_task_verified
            await emit("worker_status", {
                "worker_id": lane_id, "task_id": None,
                "status": "failed" if last_ok is False else "done",
                "phase": "idle", "attempt": 0,
                "detail": "no tasks remaining" if last_ok is not False else "last task unresolved; queue empty"
            })
            break
        # NOTE: call task_queue.task_done() in finally for each successfully dequeued task_id

        tag = pack.tasks[task_id].tag
        await emit("task_assigned", {
            "worker_id": lane_id, "task_id": task_id, "tag": tag,
            "queue_depth": task_queue.qsize(), "lane_task_index": len(lane.completed_tasks) + 1
        })

        task_passed = False
        for attempt in range(1, cfg.max_attempts + 1):   # max_attempts = 3
            if cancel_event.is_set() or budget_exceeded():
                break

            # 1) Wait for upstream LLM permit (may emit queued status honestly)
            permit = await llm_limiter.acquire_with_events(worker_id=lane_id, task_id=task_id, attempt=attempt)
            try:
                await emit("worker_status", {
                    "worker_id": lane_id, "task_id": task_id,
                    "status": "running", "phase": "repairing" if attempt > 1 else "generating",
                    "attempt": attempt, "detail": f"R{attempt} {'repair' if attempt > 1 else 'generate'}"
                })
                call_res = await llm_client.generate_code(...)   # emits llm_call_started / worker_progress / llm_call_finished
            finally:
                await permit.release()

            if cancel_event.is_set():
                break

            if not call_res.ok:
                outcome_reason = "llm_error"
                checks = synthetic_failed_checks(task, reason="llm_error", message=call_res.error_summary)
                await record_non_pytest_attempt_failure(lane_id, task_id, attempt, "llm_error", checks, call_res)
            else:
                code, method = extract_code(call_res.content)
                guard = guard_code(code) if code is not None else GuardResult(False, ["no code block found"])
                # persist artifacts/<...>/code.py, prompt.txt, raw_response.txt, meta partial
                if code is None or not guard.ok:
                    reason = "syntax_error" if code is not None and guard.syntax_error else ("guard_rejected" if code is not None else "llm_error")
                    await emit("code_generated", { ..., "ast_guard_passed": False, "ast_guard_errors": guard.errors })
                    checks = synthetic_failed_checks(task, reason=reason, message=guard.errors[0] if guard.errors else "extract failed")
                    await record_non_pytest_attempt_failure(lane_id, task_id, attempt, reason, checks, call_res)
                else:
                    await emit("code_generated", {
                        "worker_id": lane_id, "task_id": task_id, "attempt": attempt,
                        "code_ref": f"artifacts/tasks/{task_id}/attempt_{attempt}/code.py",
                        "code_bytes": len(code.encode("utf-8")), "sha256": sha256_str(code),
                        "extract_method": method, "ast_guard_passed": True, "ast_guard_errors": []
                    })
                    await emit("worker_status", {"worker_id": lane_id, "task_id": task_id,
                        "status": "running", "phase": "testing", "attempt": attempt,
                        "detail": f"R{attempt} pytest"})
                    result = await run_pytest_sandbox(..., extra_cancel_check=cancel_event)  # emits check_started + per-test check_passed/failed + pytest_finished

            passed_count = sum(1 for c in current_task_checks(state, task_id) if c.status == "passed")
            await emit("attempt_finished", {
                "worker_id": lane_id, "task_id": task_id, "attempt": attempt,
                "passed_count": passed_count, "total_checks": 4,
                "outcome": "passed" if passed_count == 4 else failure_reason_for_attempt(...),
                "duration_ms": ...
            })

            if passed_count == 4:
                task_passed = True
                break

            # Retry decision (max 2 retries total)
            if attempt < cfg.max_attempts and not cancel_event.is_set() and not budget_exceeded():
                await emit("retry_scheduled", {
                    "worker_id": lane_id, "task_id": task_id,
                    "failed_attempt": attempt, "next_attempt": attempt + 1,
                    "reason": failure_reason_for_attempt(...),
                    "failing_tests": failing_test_names(state, task_id),
                    "delay_ms": 0      # 0 artificial delay — real LLM call starts immediately
                })
                # store failure context in task_attempt_history for next repair prompt

        if task_passed:
            verified_flag = True
            task_status = "verified"
        elif cancel_event.is_set():
            verified_flag = False
            task_status = "cancelled"
            # ensure any unresolved hexes have terminal check events (emit check_failed reason="cancelled" if never resolved)
        elif budget_exceeded():
            verified_flag = False
            task_status = "cancelled"
            emit budget-related check_failed if needed
        else:
            verified_flag = False
            task_status = "failed"

        # Emit check_failed for any hex still pending/testing due to early loop break (budget/cancel)
        await emit("task_finished", {
            "task_id": task_id, "worker_id": lane_id,
            "status": task_status, "passed": count_passed_for_task(state, task_id), "total_checks": 4,
            "verified": verified_flag, "attempts_used": attempts_actually_run,
            "total_cost_usd": round(task_cost, 8), "total_tokens": task_tokens,
            "duration_ms": task_duration_ms
        })
        task_queue.task_done()
```

**Upstream permit waiting (`queued` honesty):** `llm_limiter.acquire` first tries immediate acquisition; if `in_flight >= current_limit`, it emits `worker_status {status: "queued", phase: "generating", detail: "waiting upstream slot"}` once (only if not already queued) before awaiting the condition variable, then lane transitions to `running` once acquired. That produces genuine `queued` lane rows under contention or rate limits without any fake timers.

### 6.3 Prompt construction (`backend/prompts.py`) — cache-friendly prefix design

**System message (byte-identical across ALL tasks, attempts, and lanes for a given `prompt_options` combination → maximizes provider prefix caching at $0.006/M!):**
```
You are an expert Python engineer implementing a single self-contained module `solution.py`.
Rules:
- Output ONLY one complete ```python code block. No prose, no explanations, no markdown outside that block.
- Pure Python standard library only. Do NOT import os, sys, subprocess, pathlib, socket, urllib, requests,
  httpx, ctypes, pytest, threading, multiprocessing, importlib, builtins, shutil, glob, or io.
- Do NOT use eval, exec, compile, __import__, or open. Do NOT inspect or modify files, tests, or environment.
- Implement ONLY the requested API in solution.py (you may define private helper functions/classes).
- Respect exact boundary conditions, exception types, and return types stated in the specification.
```
Prompt variations from `sig`/`trace` toggles go in the **user** message (never mutate system message mid-run — keeps system prefix cache-stable across whole run!).

**Initial user message:**
- Task title + full `spec.prompt` (unambiguous contract) + if `prompt_options.sig` is true, explicit `Required signature` block from `spec.signature`.
- Fixed instruction: "Respond with only a single ```python code block containing the full contents of `solution.py`."

**Repair user message (attempt k ≥ 2, stateless fresh messages list `[system, repair_user]`):**
- Same task contract + `signature` block (if `sig`).
- Previous code in ````python ... ```` fenced block.
- For each failing test: test name + short message/traceback excerpt (last 35 lines or 2,000 chars of the failure section from pytest output; full tracebacks if `prompt_options.trace` else 1-line error summary — real toggle effect!).
- Instruction: "Fix `solution.py` so ALL 4 tests pass while keeping already-passing behavior. Output ONLY the complete updated file in one ```python code block."

Using fresh `[system, user]` stateless messages per call (instead of growing multi-turn chat with `reasoning_content` retention requirements!) has three big advantages:
1. Avoids Moonshot's requirement to echo complete `reasoning_content` assistant messages in multi-turn requests (saves huge input tokens and avoids 400s!).
2. Each retry sees clean, complete specification + current code + failures without confused accumulated reasoning history.
3. Keeps shared prefix cache hits high.

### 6.4 Review stage (`review`) — real verification, zero theater

1. `stage_changed {stage: "review"}` then `review_started {task_ids, clean_room: true, llm_review_enabled, orchestrator_model}`.
2. **Clean-room pytest re-verification** (always runs, concurrency cap `asyncio.Semaphore(5)`):
   - Candidates: every task with `verified == true` (passed 4/4 on its final attempt). (Also run best-effort clean-room check for `verified == false` tasks only if time budget allows? Skip non-verified in clean-room subprocesses to save time — their final hexagons are already red from attempt runs — **except** `review_by_task` records clean-room status for verified ones and `not_verified` for failed ones. Decide cleanly: clean-room runs **only on tasks that passed attempt loop**; failed tasks stay red with their real failure tracebacks.)
   - For each verified task: create a brand-new directory `runs/<run_id>/review_sandbox/<task_id>/` containing **fresh pristine copy** of `test_solution.py` from repo, fresh `pytest.ini`, and the passing `code.py` from `artifacts/`; run `sys.executable -m pytest` with Job Object and 15s timeout (no LLM involved!).
   - Emit `check_started` with `suite: "review"` and `check_indices` for that task's 4 tests (makes all clean-room hexagons pulse blue rings → flip emerald on pass — visually explains what `review` stage does!).
   - Emit 4 per-test `check_passed`/`check_failed` with `suite: "review"` and then `review_task_result` with `clean_room_ok`, `clean_room_passed`, `exit_code`, `duration_ms`.
   - Save `artifacts/review/<task_id>.json`.
   - If a clean-room check fails, `state.review.clean_room_ok` reflects real count and affected hexes turn red (`task.verified` updated in reducer on `review_task_result`: `task.verified = data.clean_room_ok`; `tasks_verified` count updates honestly!). **This makes `review` genuinely load-bearing: `done` counts only clean-room-verified tasks.**
3. **Optional orchestrator LLM triage** (`llm_review == true`): runs as a single `asyncio.create_task` concurrently with clean-room pytest loop:
   - Model `cfg.models.orchestrator` (default e.g. `deepseek/deepseek-v4.1-flash-1214` or configured Kimi `kimi-k3.1-pro` — configurable; if `orchestrator` model is unset, `llm_review` forced `false`).
   - Input: compact JSON summary of unresolved tasks (task_id, tag, failing tests, last error messages truncated 1,000 chars each) — never full repo.
   - Output: free-text or JSON summary (max 600 output tokens, `reasoning_effort="low"`); parse defensively; store in `review_completed.orchestrator_summary` & `root_causes`. If call errors/times out (45s timeout), set `orchestrator_summary` to honest string `"LLM triage unavailable (<status>); clean-room verification completed"` and still complete `review`.
4. `review_completed` → `stage_changed {stage: "done"}` → write `summary.json`, finalize `manifest.json` (status, ended_at, wall_time_ms, totals, `events_sha256_raw_prefix` computed over bytes of `events.jsonl` written so far — **compute hash before emitting `run_completed`**, then emit `run_completed` containing `events_sha256` so it matches the exact byte prefix of file before its own line!) → `hub` broadcasts `run_completed` → after a brief server flush, WS closes with code `4000`.

**`events_sha256` exact definition:** let `raw_bytes` be bytes of `events.jsonl` immediately before writing the `run_completed` line (all lines `seq = 1 .. seq_of_run_completed - 1`, each ending in `\n`). `events_sha256 = hashlib.sha256(raw_bytes).hexdigest()`. Exporter re-reads `events.jsonl`, finds byte offset of line with `"seq":<n>` where `type == "run_completed"` (parse line by line tracking byte offsets — exact), hashes `data[:offset]`, asserts `== run_completed.data.events_sha256`. Clean, unambiguous, byte-exact.

---

## 7. Windows Sandbox & Subprocess Tree-Kill (`backend/sandbox.py`, `backend/guard.py`)

### 7.1 AST static guard (`guard.py`)

Runs on extracted code **before** writing `solution.py` or invoking pytest. Returns `GuardResult(ok: bool, errors: list[str], syntax_error: bool)`.

- Max source length: **32,768 bytes**. Reject larger (`code_too_large`).
- `tree = ast.parse(code)` — `SyntaxError` → `ok=False, syntax_error=True`.
- **Module allowlist** (`ALLOWED_IMPORTS`): `{"math", "re", "json", "csv", "datetime", "collections", "itertools", "functools", "heapq", "bisect", "typing", "dataclasses", "enum", "string", "decimal", "fractions", "statistics", "copy", "hashlib", "random", "textwrap"}`. (`time` and `uuid` deliberately excluded: specs pass `now` explicitly so code never sleeps or needs OS entropy.) Module root = `name.split(".")[0]` for `Import` and `node.module.split(".")[0]` for `ImportFrom`; forbid relative imports (`node.level > 0`). Everything outside allowlist is rejected with error `import_not_allowed:<module>`.
- **Forbidden call names** (`FORBIDDEN_CALLS`): `{"eval", "exec", "compile", "__import__", "open", "input", "breakpoint", "exit", "quit", "help", "globals", "locals", "vars", "getattr", "setattr", "delattr"}` (checked when `isinstance(node, ast.Call)` and `node.func` is an `ast.Name` with `id` in this set, and also when attribute `attr` is in `{"eval", "exec", "compile", "open"}` e.g. `builtins.open`). None of the 18 reference solutions use any of these — `verify-pack` runs `guard_code` on every `solution_ref.py` to guarantee zero false positives.
- **Forbidden attribute names** on any `ast.Attribute`:
  - Any `node.attr` starting with `__` that is NOT in `ALLOWED_DUNDERS = {"__init__", "__repr__", "__eq__", "__lt__", "__le__", "__gt__", "__ge__", "__len__", "__getitem__", "__setitem__", "__contains__", "__iter__", "__next__", "__call__", "__enter__", "__exit__", "__hash__"}`.
  - Any non-dunder frame, code, traceback, or format-string introspection attribute in `FORBIDDEN_ATTRS = {"gi_frame", "gi_code", "gi_yieldfrom", "cr_frame", "cr_code", "ag_frame", "ag_code", "f_builtins", "f_globals", "f_locals", "f_back", "f_code", "tb_frame", "tb_next", "co_code", "co_consts", "func_globals", "func_code", "im_func", "im_self", "format", "format_map"}` (blocks one-line non-dunder escapes like `(x for x in ()).gi_frame.f_builtins['__import__']('os')` and format-string attribute traversal).
  - Also forbid any `ast.Name` with `id` starting and ending with `__` in expressions (function/class `__init__` definitions in `FunctionDef.name`/`ClassDef.name` are still allowed via `ALLOWED_DUNDERS`). Blocks `__builtins__`, `__globals__`, `__class__`, `__subclasses__`, `__dict__`, `__mro__`, etc.
- Reference solutions (`solution_ref.py` for all 18) are written using only ordinary classes/functions/comprehensions so they pass 100% — enforced by `verify-pack` guard check.

**Honest security statement for README:** AST guard + Job Objects + clean env is strong protection against *accidental scope overreach, resource spin, file tampering, and prompt-level misbehavior* in a local single-user tool. It is **not** a formal multi-tenant sandbox against a determined adversary crafting Python VM bytecode exploits — which is also why `POST /api/runs` only accepts curated pack IDs and model IDs (never arbitrary untrusted prompt/uploaded code from the internet) and why live execution is **never hosted publicly**.

### 7.2 Clean environment & exact pytest command (empirically verified on this machine 2026-12-26)

**Empirical findings from live probes on this exact Store Python 3.10.11 install (do not regress these):**
1. `pytest` lives in Store Python's redirected **user site-packages** (`C:\Users\<user>\AppData\Local\Packages\PythonSoftwareFoundation.Python.3.10_qbz5n2kfra8p0\LocalCache\local-packages\Python310\site-packages`). Setting `PYTHONNOUSERSITE=1` would break `python -m pytest` — **never set `PYTHONNOUSERSITE`**.
2. Stripping `APPDATA`/`LOCALAPPDATA` from env works fine: `site.getuserbase()` still resolves the Store Python local-packages dir on this machine (verified import & pytest run exit `0`).
3. **Never pass `-c nul` / `-c os.devnull` on Windows.** Probe with `-c nul` caused pytest rootdir/inifile resolution to walk to `C:\` and try collecting `C:\Documents and Settings` → `PermissionError: [WinError 5]` exit code 2. Instead **write a real file `pytest.ini` (`[pytest]\n`) inside the attempt directory** and pass its absolute path to `-c`, plus pass the **absolute path to `test_solution.py`** (never `.`) with `--rootdir` and `--basetemp` set inside the attempt directory. Verified command exited `0` in `0.04s` with JUnit XML generated cleanly.
4. JUnit XML `<testsuite hostname="<hostname>" ...>` embeds the machine hostname → never copy raw `report.xml` into public bundles, and add `socket.gethostname()` to scrubber literals.

`build_clean_env(attempt_dir, python_exe)` returns **only** these keys (no inheritance of `os.environ` beyond `SystemRoot`, `WINDIR`, `COMSPEC` — all non-secret system vars; **zero `*_API_KEY` / `*_TOKEN` variables present**):

```python
def build_clean_env(attempt_dir: Path, python_exe: str) -> dict[str, str]:
    tmp_dir = attempt_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    python_home = str(Path(python_exe).resolve().parent)
    return {
        "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
        "WINDIR": os.environ.get("WINDIR", r"C:\Windows"),
        "COMSPEC": os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe"),
        "PATH": python_home + r";C:\Windows\System32;C:\Windows",
        "TEMP": str(tmp_dir),
        "TMP": str(tmp_dir),
        "TMPDIR": str(tmp_dir),
        "HOME": str(attempt_dir),
        "USERPROFILE": str(attempt_dir),
        "PYTHONPATH": str(attempt_dir),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTEST_ADDOPTS": "",
    }
```

Exact pytest argv (`sys.executable` absolute path — never `py`, never bare `pytest`):
```python
ini_path = attempt_dir / "pytest.ini"         # written by runner: "[pytest]\n"
test_file = attempt_dir / "test_solution.py"  # fresh pristine copy from repo every attempt
junit_path = attempt_dir / "report.xml"
cmd = [
    sys.executable, "-m", "pytest",
    str(test_file.resolve()),
    "-q", "--tb=short", "--show-capture=no", "--color=no",
    f"--junitxml={junit_path.resolve()}",
    "-p", "no:cacheprovider",
    "-o", "addopts=",
    "-c", str(ini_path.resolve()),
    f"--rootdir={attempt_dir.resolve()}",
    f"--basetemp={attempt_dir / 'bt'}",  # keep short: use 'bt' not long nested names
]
```
Before spawning: remove old `attempt_dir` contents (if retry reuses dir — preferred: create fresh `sandbox/<task_id>/a<k>` per attempt, and fresh `review_sandbox/<task_id>` for review so nothing stale persists), copy `test_solution.py` from `tasks/core-72/<task_id>/test_solution.py` (read from repo, never from a previous attempt dir), write `pytest.ini`, then write model `solution.py` (`code` string, UTF-8). `solution.py` cannot overwrite `test_solution.py` via filesystem APIs because `open` is banned by AST guard.

### 7.3 Process creation, Job Objects & timeout execution (no pipe/thread deadlocks)

Run blocking process lifecycle in a worker thread via `loop.run_in_executor(executor, blocking_run, spec)` (`ThreadPoolExecutor(max_workers=12)` owned by `RunEngine` and shut down in `finally` with `wait=False` after all jobs terminated). Inside `blocking_run`:

1. Create Job Object (named `None` → unnamed kernel object so zero name collisions). **Fail closed on Windows:** if `win32job` import, Job creation, or Job assignment fails on `win32`, immediately kill any spawned process and raise `SandboxError` — **never** silently fall back to running unprotected code on Windows:
   ```python
   job = win32job.CreateJobObject(None, "")
   info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
   info["BasicLimitInformation"]["LimitFlags"] = (
       win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
       | win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
       | win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY
       | win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
   )
   info["BasicLimitInformation"]["ActiveProcessLimit"] = 2   # pure Python tests spawn 0 children
   info["JobMemoryLimit"] = 512 * 1024 * 1024                 # 512 MiB total across entire Job
   info["ProcessMemoryLimit"] = 512 * 1024 * 1024             # 512 MiB per process
   win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
   ```
2. Spawn process at below-normal CPU priority so 10 parallel CPU loops cannot starve FastAPI or the UI:
   ```python
   BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
   proc = subprocess.Popen(
       cmd,
       cwd=str(attempt_dir.resolve()),
       env=build_clean_env(attempt_dir.resolve(), sys.executable),
       stdin=subprocess.DEVNULL,
       stdout=subprocess.PIPE,
       stderr=subprocess.STDOUT,     # single merged pipe -> no dual-pipe fill deadlock
       bufsize=-1,
       creationflags=(
           subprocess.CREATE_NO_WINDOW
           | subprocess.CREATE_NEW_PROCESS_GROUP
           | BELOW_NORMAL_PRIORITY_CLASS
       ),
       close_fds=True,
   )
   try:
       win32job.AssignProcessToJobObject(job, proc._handle)   # pywin32 accepts process handle int
   except Exception:
       proc.kill()
       proc.wait(timeout=3)
       raise
   ```
   (Using `OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, proc.pid)` and closing the handle in `finally` is also valid. Fail closed on any assignment error.)
3. Register `(job, proc)` in run-scoped `active_procs: set` (protected by `threading.Lock`) so `engine.cancel()` and server shutdown can iterate and call `win32job.TerminateJobObject(job, 1)` immediately from the asyncio side.
4. Drain stdout with a hard 1 MB RAM cap and watchdog timeout (do **not** use unbounded `proc.communicate()`):
   - Start a `threading.Timer(timeout_s, kill_fn)` right after Job assignment. `kill_fn` sets `timed_out = True` and calls `win32job.TerminateJobObject(job, 1)` (with `taskkill /PID <pid> /T /F` fallback *only while `proc` handle is still open* if `TerminateJobObject` raises). `cancel()` from asyncio also calls `TerminateJobObject` directly on all registered Jobs.
   - In the blocking worker thread, read `proc.stdout` in 64 KB chunks (`while True: chunk = proc.stdout.read(65536); if not chunk: break`), appending into `buf` only while `len(buf) < 1_048_576` (1 MB) and discarding excess bytes until EOF (prevents infinite `print` loops from OOMing FastAPI). When the watchdog kills the Job, the pipe closes and `read()` returns EOF immediately. Then call `proc.wait(timeout=3.0)`. Record `output_truncated_during_capture: bool` in meta if >1 MB hit (distinct from export's 24 KB inspector truncation).
6. Cleanup in `finally`: `timer.cancel()`, remove from `active_procs`, close `job` handle via `win32job.CloseHandle`? `win32job` handles are PyHANDLE objects → call `job.Close()` (pywin32 PyHANDLE `.Close()` method — verify exact method in `P1-T5` with a unit test asserting handle closed & process dead; fallback `win32api.CloseHandle(job)`). Closing last handle with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` also guarantees any surviving grandchild is terminated.
7. Outer async wrapper `await loop.run_in_executor(...)` — because `blocking_run` is self-terminating via its timer and Job Object, the executor thread **always exits within `timeout_s + ~2s`** even if asyncio side is cancelled (wrap await in `asyncio.shield`? On asyncio cancellation from `cancel_run`, call `terminate_active_jobs()` first then await task with grace `3s` — thread unblocks immediately because Job kill closes stdout pipe). Zero zombie threads.

### 7.4 JUnit XML → per-test results (`parse_junit`)

Parse `report.xml` with `xml.etree.ElementTree.fromstring` after checking file size <5 MB and rejecting any `<!DOCTYPE` or `<!ENTITY` declarations (anti-XXE/XML-bomb). Find all `.//testcase` elements. Map by `tc.attrib["name"]`.

Decision logic for each expected test name in `spec.test_names` (4 names):
- If `timed_out`: result = `outcome: "timeout"` → emitted as `check_failed` with `reason: "timeout"`, `message: "pytest exceeded {timeout_s}s timeout (Job Object terminated)"`, `passed=False`. (All 4 fail on timeout — partial JUnit never written on SIGKILL-equivalent.)
- Else if `report.xml` missing/unparseable OR `exit_code not in (0, 1)`: all 4 `check_failed` with `reason: "collection_error"`, `message` = last 500 chars of pytest output (includes import errors / syntax errors from module import!).
- Else (`exit_code` is 0 or 1):
  - Extra unexpected testcase names present (not in `spec.test_names`) or expected names missing: mark affected/whole task failed with `reason: "collection_error"` (`message: "unexpected/missing test nodeids"`). Expected 4 exact names only.
  - For each expected name:
    - child `<skipped>` present → `outcome = "skipped"` → `check_failed` (`reason: "skipped"`). **Skipped never turns green.**
    - child `<error>` present → `outcome = "error"` → `check_failed` (`reason: "error"`), `message` = `tc.find("error").attrib.get("message", "")[:300]` + failure text tail.
    - child `<failure>` present → `outcome = "failed"` → `check_failed` (`reason: "assertion"`), `message` = failure `message` attr first line (trimmed to 240 chars; full traceback already in `pytest_output.txt` and used in repair prompt).
    - none of the above (`passed` in JUnit): if `exit_code == 0` OR (`exit_code == 1` — suite exit 1 caused by sibling failures, this test's own result is still a genuine pytest pass): emit `check_passed` (`outcome: "passed"`).
- **Attempt-level pass condition (worker retry stop & task `verified` before review):** `exit_code == 0` AND all 4 per-test results are `passed` (no failure/error/skipped/missing). Emit `pytest_finished` with real `exit_code`, `timed_out`, `duration_ms`, `passed_count` (0..4), `failed_count` (`4 - passed_count`), `output_artifact` ref, and `stdout_tail` (last 400 chars, newlines replaced with ` ↵ ` for clean single-line log/tooltip).
- Green hexagon semantics note (aligns `PLAN.md` Rule 2): hexagon green = this specific pytest test case had real `passed` outcome from an executed pytest process; suite `exit_code == 0` is shown in `pytest_finished`, Inspector, and gates task `verified` + clean-room review. This lets a user see "3/4 green, 1 red" on attempt 1 and all 4 green when retry brings `exit_code` to 0.

### 7.5 `verify-pack` (zero-LLM pack self-test)

`python -m backend.cli verify-pack core-72` runs without any API keys:
1. Validates `pack.json` order (18 unique IDs), each `spec.json` fields, `test_names` length 4 and exact match to AST top-level `def test_<name>` functions in `test_solution.py` (and no `@pytest.mark.parametrize` decorators on them).
2. Runs `guard_code` on `solution_ref.py` for all 18 → must all pass AST guard.
3. Runs all 18 reference solutions sequentially through `run_pytest_sandbox` → each must have `exit_code == 0`, `4/4` `passed`, total time <15s.
4. Runs negative controls: for at least 6 designated tasks (hardcoded fixture buggy snippets in `tests/fixtures/buggy_snippets.json` or inline in CLI check — keep `buggy_snippets.json` in `tests/fixtures/`), runs deliberately broken implementation → asserts specific expected tests fail and non-target tests pass (proves red dots discriminate real failures, not all-or-nothing noise).
5. Prints table of 18 tasks × 4 test names with `PASS`/`FAIL` and exits `0` iff all 72 reference tests passed.

---

## 8. LLM Client (`backend/llm.py`) & Code Extraction (`backend/extract.py`)

### 8.1 `config/models.json` structure

Two-level config: `providers` define `base_url`, `api_key_env`, HTTP parameter conventions; `models` map `model_id` → `provider`, param overrides, and UI labels. **Request bodies from browser/HTTP can only reference `model_id` keys present in `config/models.json` `models` (the allowlist); `base_url` and API keys always come from server-side config/env — never from client request body (anti-SSRF & anti-key-leak).**

```json
{
  "default_executor_model": "moonshotai/kimi-k3.2-flash",
  "default_orchestrator_model": "deepseek/deepseek-v4.1-flash-1214",
  "providers": {
    "openrouter": {
      "base_url": "https://openrouter.ai/api/v1",
      "api_key_env": "OPENROUTER_API_KEY",
      "max_token_param": "max_tokens",
      "effort_style": "top_level",
      "omit_sampling": true,
      "extra_body": { "usage": { "include": true } },
      "supports_cache_ttl": false,
      "pricing_url": "https://openrouter.ai/api/v1/models"
    },
    "moonshot": {
      "base_url": "https://api.moonshot.ai/v1",
      "api_key_env": "MOONSHOT_API_KEY",
      "max_token_param": "max_completion_tokens",
      "effort_style": "top_level",
      "omit_sampling": true,
      "extra_body": { "stream_options": { "include_usage": true } },
      "supports_cache_ttl": true
    }
  },
  "models": {
    "moonshotai/kimi-k3.2-flash": {
      "provider": "openrouter",
      "label": "Kimi K3.2 Flash",
      "short_label": "k3.2-flash",
      "context_length": 1048576,
      "allowed_efforts": ["low", "high", "max"],
      "notes": "Thinking always on; default effort is max upstream -> always send explicit effort; omit temperature."
    },
    "kimi-k3.2-flash": {
      "provider": "moonshot",
      "label": "Kimi K3.2 Flash (Moonshot direct)",
      "short_label": "k3.2-flash",
      "context_length": 1048576,
      "allowed_efforts": ["low", "high", "max"],
      "notes": "Currently sales-gated on Moonshot platform per docs 2026-12-26."
    },
    "kimi-k3.1-pro": {
      "provider": "moonshot",
      "label": "Kimi K3.1 Pro (Moonshot direct)",
      "short_label": "k3.1-pro",
      "context_length": 1048576,
      "allowed_efforts": ["low", "high", "max"]
    },
    "moonshotai/kimi-k3.1-pro": {
      "provider": "openrouter",
      "label": "Kimi K3.1 Pro",
      "short_label": "k3.1-pro",
      "context_length": 1048576,
      "allowed_efforts": ["low", "high", "max"]
    },
    "deepseek/deepseek-v4.1-flash-1214": {
      "provider": "openrouter",
      "label": "DeepSeek V4.1 Flash 1214",
      "short_label": "ds-v4.1-flash",
      "context_length": 1048576,
      "allowed_efforts": ["low", "high", "max"],
      "param_overrides": { "omit_effort_if_unsupported": true }
    },
    "deepseek/deepseek-v4.1-flash": { "provider": "openrouter", "short_label": "ds-v4.1-flash", "label": "DeepSeek V4.1 Flash", "context_length": 1048576, "allowed_efforts": ["low", "high", "max"] },
    "minimax/minimax-m3.1-flash": { "provider": "openrouter", "short_label": "m3.1-flash", "label": "MiniMax M3.1 Flash", "context_length": 1048576, "allowed_efforts": ["low", "high", "max"] },
    "minimax/minimax-m4": { "provider": "openrouter", "short_label": "m4", "label": "MiniMax M4", "context_length": 1048576, "allowed_efforts": ["low", "high", "max"] },
    "qwen/qwen4-35b-a3b": { "provider": "openrouter", "short_label": "qwen4-35b", "label": "Qwen4 35B A3B", "context_length": 1048576, "allowed_efforts": ["low", "high", "max"] },
    "openai/gpt-6.2-sol": { "provider": "openrouter", "short_label": "gpt-6.2-sol", "label": "GPT 6.2 Sol", "context_length": 1050000, "allowed_efforts": ["low", "high", "max"], "param_overrides": { "omit_sampling": true } },
    "anthropic/claude-opus-5.5": { "provider": "openrouter", "short_label": "opus-5.5", "label": "Claude Opus 5.5", "context_length": 200000, "allowed_efforts": ["low", "high", "max"], "param_overrides": { "omit_sampling": true } }
  }
}
```
Notes on above:
- `anthropic/claude-opus-5.5` context length shown `200000` above as placeholder — read live `context_length` from OpenRouter `/models` catalog at startup and override `context_length` from live catalog whenever available (fallback file `config/pricing_fallback.json` stores verified values fetched in `P0-T1` directly from `/api/v1/models` so fallbacks are exact, never guessed — task `P0-T1` writes `pricing_fallback.json` programmatically from the live response).
- After `P0-T2` smoke test, update `default_executor_model` to `moonshotai/kimi-k3.2-flash` if verified reachable; else set to best verified Flash fallback (`deepseek/deepseek-v4.1-flash-1214` default fallback). Add env overrides `EXECUTOR_MODEL`, `ORCHESTRATOR_MODEL` read by `Settings` (validated against `models` keys).
- `effort_style` options: `"top_level"` (`body["reasoning_effort"] = effort`), `"reasoning_obj"` (`body["reasoning"] = {"effort": effort}`), `"none"` (omit effort). For OpenRouter `moonshotai/kimi-k3.2-flash` `supported_parameters` lists both `reasoning_effort` and `reasoning` — `P0-T2` tests top-level `reasoning_effort` first and records whether reasoning token counts actually respond to `low` vs `max` (proves effort parameter isn't being silently ignored!). If top-level `reasoning_effort` is ignored (e.g. identical reasoning tokens across efforts on tiny probe), switch `effort_style` to `"reasoning_obj"` for OpenRouter profile and re-verify. That is a smart empirical check — include in `smoke_api.py` acceptance.

### 8.2 Request construction & SSE streaming

Build body per call from resolved profile:
```python
body = {
    "model": model_id,               # exact model_id string from config (e.g. "moonshotai/kimi-k3.2-flash")
    "messages": messages,            # [{"role":"system","content":...}, {"role":"user","content":...}]
    "stream": True,
    profile["max_token_param"]: max_output_tokens,   # "max_tokens" or "max_completion_tokens"
}
# effort (if profile effort_style != "none" and effort in model allowed_efforts)
# omit_sampling: do NOT add temperature/top_p/presence_penalty/frequency_penalty/n
# supports_cache_ttl: if cfg.cache_ttl in ("5m","1h"): body["prompt_cache_options"] = {"ttl": cfg.cache_ttl}
# merge profile extra_body (e.g. usage.include) + stream_options {"include_usage": True} (removable on 400)
```
Headers: `Authorization: Bearer <api_key>`, `Content-Type: application/json`, and for OpenRouter optional `HTTP-Referer: https://github.com/<owner>/exitzero` (public repo URL only — never local path) and `X-Title: ExitZero`. **Headers dict is never written to disk or events.**

HTTP client & timeouts:
- Shared `httpx.AsyncClient` per provider (`base_url` from profile, headers including Authorization constructed in memory only; `timeout=httpx.Timeout(connect=10.0, read=45.0, write=15.0, pool=30.0)`, `limits=httpx.Limits(max_connections=32, max_keepalive_connections=16)`).
- Wrap whole call coroutine in `asyncio.wait_for(..., timeout=150.0)` (`llm_call_timeout_s` default 150s — pure asyncio coroutine so timeout cancels cleanly and closes response stream via `async with` exit, no threads involved).
- Stream loop:
  ```python
  async with client.stream("POST", "/chat/completions", json=body) as resp:
      if resp.status_code != 200:
          raw_err = (await resp.aread()).decode("utf-8", errors="replace")[:4096]
          raise HttpStatusError(resp.status_code, raw_err, dict(resp.headers))  # headers kept in memory only for Retry-After
      async for line in resp.aiter_lines():
          if not line or line.startswith(":"): continue    # SSE comment keep-alive
          if not line.startswith("data:"): continue
          payload = line[5:].strip()
          if payload == "[DONE]": break
          chunk = json.loads(payload)   # guard JSONDecodeError -> ignore partial keepalive
          if chunk.get("error"): raise HttpStatusError(502, json.dumps(chunk["error"])[:500], {})
          u = chunk.get("usage")
          if isinstance(u, dict): last_usage = u
          for choice in chunk.get("choices") or []:
              delta = choice.get("delta") or {}
              rc = delta.get("reasoning_content") or delta.get("reasoning") or ""
              c = delta.get("content") or ""
              reasoning_chars += len(rc)
              content_chars += len(c)
              if c: content_parts.append(c)
              if choice.get("finish_reason"): finish_reason = choice["finish_reason"]
  ```
- **Only `content_parts` (`content` deltas) go into `extract_code` — never `reasoning`/`reasoning_content`!** (Reasoning text often contains draft code blocks that would be extracted wrongly!)
- `ttft_ms`: measured via `time.perf_counter()` at first chunk carrying non-empty `content` OR non-empty reasoning (record `ttft_ms` = time to first token delta of any kind, and `first_content_ms` optional in meta — keep `ttft_ms` = first non-empty delta of either type, documented).
- Progress emission: every ≥250 ms since last progress emit AND (`content_chars + reasoning_chars - last_emitted_chars >= 40`): emit `worker_progress` with exact `streamed_chars` (content chars), `streamed_reasoning_chars`, `chars_per_sec` = delta content chars / delta seconds over window (`round(rate, 1)`). After `llm_call_finished` at least final numbers are accurate (`streamed_chars` last value may lag by ≤250ms — set `llm_call_finished` removes call from `active_calls` in reducer so final UI shows clean completed call + real `output_tokens`).
- Non-streaming fallback: if HTTP 400 error text mentions `stream` and param-strip did not already retry `stream=False` once, retry once with `"stream": False` (parse `data["choices"][0]["message"]["content"]`, `data["usage"]`, `data["id"]` — emit `llm_call_finished` normally, no progress events).

### 8.3 Retries, 429 handling, AIMD concurrency, and HTTP 400 param fallback

Per LLM call wrapper (`llm_client.complete(...)`) loop with `total_http_attempts = 0`, `network_retries = 0`, `param_fallbacks: list[str] = []` (hard cap `total_http_attempts < 8`):

- **Pre-flight budget check with in-flight reservation (in engine before starting a new attempt):** under an `asyncio.Lock`, compute `est_call_usd = estimate_worst_case_call_usd(model_profile, max_output_tokens)` and check `state.cost.cost_usd_total + reserved_inflight_usd + est_call_usd > cfg.budget_usd` (allowing the very first call if `cost_usd_total == 0 and reserved_inflight_usd == 0 and est_call_usd <= cfg.budget_usd`). Reserve `est_call_usd` before dispatching and release it in `finally` when the call finishes. Prevents 10 parallel lanes from simultaneously overshooting `budget_usd`. If exceeded → raise `BudgetExceeded` in lane loop (engine emits `budget_exceeded` once + resolves tasks).
- **Error text sanitization:** route **every** upstream error string (`llm_throttled.message`, `llm_call_finished.error_summary`, `run_error.message`, and `artifacts/llm/<call_id>.json`) through a shared `sanitize_error_text()` helper that strips `sk-or-*`, `sk-*`, `Bearer ...`, and loaded API key literals before persisting or logging.
- **Success (HTTP 200 & content or finish_reason received):** AIMD `on_success()` (`success_streak += 1`; if `success_streak >= 10` and `current_limit < concurrency_cap`: `current_limit += 1`, `success_streak = 0`). Extract `usage`, `cost_usd`, `provider_request_id` (`chunk["id"]` or `resp.headers.get("x-request-id")` — record response `id` string in `llm_call_finished.provider_request_id`; also store header `x-request-id` if present as `gateway_request_id` in `meta.json` — both are non-secret proof IDs).
- **HTTP 429 or 5xx (`{500, 502, 503, 504}`) or `httpx.TransportError` / `asyncio.TimeoutError`:**
  - If `status == 429`: AIMD `on_throttle()`: `current_limit = max(2, int(current_limit * 0.7))` under lock, `success_streak = 0`, `limiter.cond.notify_all()`.
  - Increment `network_retries`; if `network_retries > 4` (max 4 retries = 5 network tries; overall cap 8 HTTP attempts) → fail call (`CallResult(ok=False, error_summary=..., status_code=...)`).
  - Compute delay: parse `Retry-After` header float (if present) → `ra_s`; `exp = min(30.0, 1.0 * (2 ** (network_retries - 1)))`; `jitter = random.uniform(0.5, 1.5) * exp`; `delay_s = max(jitter, min(60.0, ra_s))` if `ra_s` present else `jitter`.
  - Emit `llm_throttled` (`worker_id`, `model`, `scope`: `"http_429"` if 429 else `"http_5xx"` or `"network"`, `retry_after_ms` = `int(delay_s*1000)` = actual sleep duration, `http_attempt` = `network_retries`, `concurrency_limit` = `current_limit`, `message` = first 160 chars of sanitized error message with API keys stripped — never include raw response headers).
  - `await asyncio.sleep(delay_s)` (cancellable on `cancel_event` via `asyncio.wait` on sleep task vs cancel wait task).
- **HTTP 400 (`status == 400`):** try parameter fallback BEFORE treating as fatal (only if body mentions param or param present in body):
  - `REMOVABLE_PARAMS` ordered by preference to strip on match in error text: `prompt_cache_options`, `stream_options`, `usage`, `response_format`, `temperature`, `top_p`. **Safety invariant:** NEVER strip `max_tokens`, `max_completion_tokens`, `reasoning_effort`, or `reasoning` (dropping them lets K3.2 Flash silently default to `max` effort and 131,072 output tokens!). Only allow *translating* `reasoning_effort` (`top_level` → `reasoning_obj`) once or *toggling* `max_tokens` ↔ `max_completion_tokens` once—never omitting them; fail fast if rejected.
  - `max_tokens`/`max_completion_tokens` mismatch: if error text mentions `max_tokens` or `max_completion_tokens` and `max_token_param` not yet toggled → toggle `max_token_param` to the other name, record `param_fallbacks.append(f"token_param:{new}")`.
  - Apply at most 3 param-fallback mutations per call (not counted in `network_retries`); emit no fake error — include `param_fallbacks` in `llm_call_finished` and `meta.json` and add one log line via `llm_throttled`? No — `llm_throttled` is specifically for throttling; log line for param fallback can be derived from `llm_call_finished` when `param_fallbacks` non-empty (`tokens ... (param fallback: ...)`) or add `scope: "param_fallback"` to `llm_throttled` enum — cleaner: rename log mapping to allow `worker_status` detail suffix or include `param_fallback` info in `code_generated`? Keep simple: emit `worker_status` with `detail: f"param fallback: {','.join(param_fallbacks)}"`? Avoid extra worker_status noise — just record `param_fallbacks` on `llm_call_finished` and show in Inspector & run log line for `llm_call_finished` when `param_fallbacks` non-empty. Clean.
  - If 400 not recoverable via param fallback → `CallResult(ok=False, error_summary="HTTP 400: ...", status_code=400)` (consumes one attempt, emits `check_failed` reason `llm_error` — visible honestly).
- **Auth errors (401/403) or model-not-found (404):** non-retryable immediately (`CallResult(ok=False, error_summary=...)`); engine also records provider status degraded in memory so `/api/providers/status` shows real failure on next fetch.

### 8.4 Usage, cached tokens & cost accounting

Extract from `last_usage` dict (`u`):
- `input_tokens = int(u.get("prompt_tokens") or 0)`
- `output_tokens = int(u.get("completion_tokens") or 0)`
- `cached_input_tokens`:
  - `u.get("prompt_tokens_details", {}).get("cached_tokens")` if present
  - else `u.get("prompt_cache_hit_tokens")` if present (Moonshot direct shape)
  - else `0` (and `usage_missing` flag true if `u` is `None`).
- `reasoning_tokens = (u.get("completion_tokens_details") or {}).get("reasoning_tokens")` → int or `0` (subset of `output_tokens` — never add `reasoning_tokens` into `total` on top of `output_tokens`!). `total_tokens = input_tokens + output_tokens` (define `total` in `cost_updated` explicitly as `input + output` — standard billing total where reasoning is already inside output).
- `cost_usd` & `cost_source`:
  - If `isinstance(u, dict)` and `u.get("cost")` is `int`/`float` and `u["cost"] >= 0`: `cost_usd = float(u["cost"])`, `cost_source = "provider_reported"` (OpenRouter `usage.include` returns exact billed cost!).
  - Else token×price estimate using `pricing_snapshot[model_id]` (live catalog merged with fallback):
    `in_price`, `out_price` ($/M); `cache_price` = `cache_read_per_m` if not None else `in_price`;
    `cost_usd = ((input_tokens - cached_input_tokens) * in_price + cached_input_tokens * cache_price + output_tokens * out_price) / 1_000_000`,
    `cost_source = "token_estimate"` (if `input_tokens == 0 and output_tokens == 0` and usage missing → `cost_usd = 0.0`, `cost_source = "unavailable"` and `meta.json` flags `usage_missing: true` so meter shows `≈` and README explains).
- `cost_updated` emitted by engine immediately after every `llm_call_finished` (cumulative sums maintained by engine from per-call exact floats, rounded on emission with `round(v, 8)`):
  - `cost_usd_total`, `cost_by_model` (dict model_id → cumulative rounded 8), `tokens` (`{input, output, cached_input, reasoning, total}`), `llm_calls` (completed calls count), `exact_cost_ratio` (`provider_reported_calls / max(1, llm_calls)`, rounded 3), `budget_usd`, `active_llm_limit` (`current_limit` from AIMD limiter).

### 8.5 Code extraction (`extract.py`)

`extract_code(content: str) -> tuple[str | None, str]` (`method` values: `"fence"`, `"fence_unclosed"`, `"json"`, `"raw"`, `"none"`):
1. Find all closed fenced blocks via line-anchored regex `re.finditer(r"(?ms)^```[ \t]*(python|py)?[ \t]*\r?\n(.*?)^```[ \t]*$", content)`. Iterate matches **in reverse order** (final answer block tends to come last after any thinking-out-loud prose in `content` — though we explicitly instruct no prose): take `body` stripped of leading/trailing blank lines; try `ast.parse(body)`; accept if it parses AND contains at least one top-level `FunctionDef`/`AsyncFunctionDef` or `ClassDef` (or `Assign` of class? class/function defs expected by all 18 specs — all 18 expect a class or function!). Return `(body + "\n", "fence")`.
2. Unclosed last fence (model hit `max_tokens` mid-code): find last occurrence of `^```(?:python|py)?\s*\n` (`re.MULTILINE`) with no closing fence after it → slice to end of string → return `(slice, "fence_unclosed")` (AST guard will report real `SyntaxError` and feed it back into repair on next attempt — honest & self-correcting).
3. JSON object fallback: if `content.strip()` parses via `json.loads` as dict with `"files"` dict containing `"solution.py"` string OR `"code"` string → return that string, `"json"`.
4. Raw fallback: if `content.strip()` parses via `ast.parse` and contains a top-level def/class → return `content.strip() + "\n"`, `"raw"`.
5. If closed fences existed but none parsed: return last closed fence body with method `"fence"` (guard reports exact `SyntaxError` line/col for repair feedback!). Otherwise return `(None, "none")`.

---

## 9. Event Contract & JSONL Recording

### 9.1 Envelope & validation

Every line in `events.jsonl` and every live WS data frame (non-`control` messages) is one JSON object conforming to:

```json
{
  "v": 1,
  "seq": 42,
  "run_id": "20261226-143012-a7f2",
  "ts": "2026-12-26T14:30:18.412Z",
  "t_ms": 6308,
  "stage": "run",
  "type": "check_passed",
  "data": { }
}
```
- `v`: integer `1`.
- `seq`: integer ≥1, strictly contiguous (`1, 2, 3, ...`) per `run_id`. Assigned by `RunRecorder` under `asyncio.Lock`.
- `run_id`: string (matches directory name and `manifest.run_id`).
- `ts`: ISO-8601 UTC wall time string with milliseconds and `Z` suffix (`datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")`) — human-readable audit timestamp; **never used for replay timing**.
- `t_ms`: integer monotonic milliseconds since `run_started` (`t0 = time.monotonic()` set just before emitting `run_started`, so `run_started.t_ms == 0`); non-decreasing (`max(prev_t_ms, computed)`). **Replay clock uses `t_ms` exclusively.**
- `stage`: current stage string at emission time (`"live" | "spawn" | "run" | "review" | "done" | "cancelled" | "failed"`), tracked by recorder; `stage_changed` event carries new `stage` both top-level and in `data.stage` (recorder updates current stage before writing that line).
- `type`: one of the 25 literal event types below.
- `data`: typed Pydantic model per event (`ConfigDict(extra="forbid")`). Pydantic models in `backend/events.py` define the exact schema; frontend TypeScript mirrors field names in `state/types.ts`.

### 9.2 Exact `data` payloads per event type (examples with realistic values)

All examples below show just `data` (envelope fields above apply to all).

1. **`run_started`** — first event (`seq=1`, `t_ms=0`, `stage="live"`). Includes full task/test metadata so `RunState` is self-contained from events alone:
```json
{
  "pack_id": "core-72", "pack_version": "1.0.0", "pack_hash": "9f3c2a1b...",
  "models": { "executor": "moonshotai/kimi-k3.2-flash", "orchestrator": null },
  "config": {
    "lane_count": 10, "concurrency_cap": 10, "effort": "low",
    "max_output_tokens": 4096, "budget_usd": 2.0, "max_attempts": 3,
    "pytest_timeout_s": 15.0, "llm_review": false, "cache_ttl": "5m",
    "prompt_options": { "spec": true, "sig": true, "trace": true }
  },
  "pricing_snapshot": {
    "moonshotai/kimi-k3.2-flash": { "input_per_m": 0.3, "output_per_m": 1.2, "cache_read_per_m": 0.006, "cache_write_per_m": null, "context_length": 1048576, "source": "openrouter_live" }
  },
  "runner": { "platform": "win32", "python_version": "3.10.11", "pytest_version": "8.3.4" },
  "tasks": [
    { "task_id": "token_bucket", "title": "Token bucket rate limiter", "tag": "RATE-LIMIT",
      "test_names": ["test_basic_burst_and_refill", "test_fractional_accumulation", "test_capacity_ceiling", "test_time_regression_safety"] }
  ],
  "baseline_run_id": null
}
```
(`tasks` array in example abbreviated to 1 item for readability — always contains all 18 in pack order. Reducer initializes `tasks` dict and `checks` 72 array from this array.)

2. **`stage_changed`**
```json
{ "stage": "run", "reason": "all tasks queued and 10 lanes spawned" }
```
3. **`plan_created`**
```json
{
  "policy": "lpt_history", "orchestrator_kind": "local_scheduler",
  "queue_order": ["cron_next", "semver", "lru_ttl", "token_bucket"],
  "assignments": [{ "lane_id": "exec-01", "task_id": "cron_next" }],
  "estimated_durations_ms": { "cron_next": 9100, "semver": 8200 },
  "history_source_runs": 4,
  "duration_ms": 6
}
```
(`queue_order` has all 18 `task_id`s; `assignments` has initial `min(lane_count, 18)` assignments; `orchestrator_kind` is `"local_scheduler"` — accurate label in left panel.)

4. **`worker_spawned`**
```json
{ "worker_id": "exec-01", "lane_index": 0, "model": "moonshotai/kimi-k3.2-flash", "effort": "low" }
```
5. **`task_assigned`**
```json
{ "worker_id": "exec-03", "task_id": "semver", "tag": "SEMVER", "queue_depth": 7, "lane_task_index": 1 }
```
6. **`worker_status`**
```json
{ "worker_id": "exec-03", "task_id": "semver", "status": "running", "phase": "repairing", "attempt": 2, "detail": "R2 repair" }
```
`status` enum: `"queued" | "running" | "done" | "failed"`. `phase` enum: `"idle" | "generating" | "testing" | "repairing" | "reviewing"`. `task_id` nullable (`null` when lane retires). `detail` string ≤120 chars (short human label, no paths).

7. **`llm_call_started`**
```json
{
  "call_id": "call-0007-a2", "worker_id": "exec-03", "task_id": "semver", "purpose": "repair",
  "attempt": 2, "model": "moonshotai/kimi-k3.2-flash",
  "base_url_host": "openrouter.ai", "effort": "low", "max_output_tokens": 4096
}
```
`purpose` enum: `"code" | "repair" | "review_triage"`. `worker_id` and `task_id` nullable (`null` for orchestrator triage call). `base_url_host` is hostname only (`urlsplit(base_url).hostname`) — no path, no key.

8. **`worker_progress`** (throttled ≤4/s per call)
```json
{
  "call_id": "call-0007-a2", "worker_id": "exec-03", "task_id": "semver",
  "streamed_chars": 820, "streamed_reasoning_chars": 410, "chars_per_sec": 612.5
}
```
Exact character counters from SSE deltas (explicitly named `chars`, never mislabeled `tokens`).

9. **`llm_call_finished`**
```json
{
  "call_id": "call-0007-a2", "worker_id": "exec-03", "task_id": "semver", "purpose": "repair",
  "attempt": 2, "model": "moonshotai/kimi-k3.2-flash", "ok": true,
  "provider_request_id": "gen-1780000000-abcdef123456", "latency_ms": 4210, "ttft_ms": 680,
  "tokens": { "input": 980, "output": 1120, "cached_input": 640, "reasoning": 260 },
  "cost_usd": 0.001436, "cost_source": "provider_reported", "finish_reason": "stop",
  "http_retries": 0, "param_fallbacks": [], "error_summary": null
}
```
`cost_usd` rounded to 8 decimals. `tokens.*` integers ≥0 (if usage missing, zeros + `cost_source: "unavailable"`). `finish_reason` string or `null` (e.g. `"length"` shown honestly in Inspector).

10. **`llm_throttled`**
```json
{
  "worker_id": "exec-05", "model": "moonshotai/kimi-k3.2-flash",
  "scope": "http_429", "retry_after_ms": 2000, "http_attempt": 1,
  "concurrency_limit": 7, "message": "Rate limit reached for model, retrying"
}
```
`scope` enum: `"http_429" | "http_5xx" | "network"`. `retry_after_ms` = actual backoff sleep applied by client. `concurrency_limit` = AIMD effective limit after this event (allows UI to display real effective concurrency).

11. **`code_generated`**
```json
{
  "worker_id": "exec-03", "task_id": "semver", "attempt": 1,
  "code_ref": "artifacts/tasks/semver/attempt_1/code.py",
  "code_bytes": 2140, "sha256": "b5d4045c3f466fa91fe2cc6abe79232a1a57cdf104f7a26e716e0a1e2789df78",
  "extract_method": "fence", "ast_guard_passed": true, "ast_guard_errors": []
}
```
`code_ref` is POSIX-style relative path from run dir (uses forward slashes). On guard failure `code_ref` still points to saved rejected `code.py` (or `null` if no code extracted → type `str | None`).

12. **`check_started`**
```json
{
  "worker_id": "exec-03", "task_id": "semver", "attempt": 1, "suite": "attempt",
  "check_indices": [44, 45, 46, 47], "check_names": ["test_strict_parse", "test_precedence", "test_caret_ranges", "test_tilde_ranges"],
  "timeout_s": 15.0, "pid": 18432
}
```
`check_indices` are global indices `0..71` into `state.checks` (`i` computed deterministically by reducer as `task_order_index * 4 + test_index`, cross-checked with `check_indices` — reducer matches on `(task_id, test_name)` pair or `check_indices` with validation they belong to `task_id` — specify reducer matches `check_indices` and asserts `state.checks[idx].task_id == data.task_id`, ignoring mismatched indices defensively in favor of matching `(task_id, test_name)` map so duplicate/out-of-range indices never corrupt other tasks' hexes! Implement reducer mapping via precomputed `check_index_by_key["<task_id>::<test_name>"]` and iterating `zip(check_names or expected, check_indices)` — cleanest: include `tests: [{ "check_index": 44, "test_name": "test_strict_parse" }]` array instead of parallel arrays to eliminate index alignment bugs!). Use this exact `tests` field shape for `check_started`:
```json
{
  "worker_id": "exec-03", "task_id": "semver", "attempt": 1, "suite": "attempt",
  "tests": [
    { "check_index": 44, "test_name": "test_strict_parse" },
    { "check_index": 45, "test_name": "test_precedence" },
    { "check_index": 46, "test_name": "test_caret_ranges" },
    { "check_index": 47, "test_name": "test_tilde_ranges" }
  ],
  "timeout_s": 15.0, "pid": 18432
}
```
Reducer resolves each entry by `test_name` lookup in `task`'s 4 checks (guaranteed match by pack contract), uses `check_index` only if consistent (`state.checks[idx].test_name == entry.test_name`). Clean.

13. **`check_passed`**
```json
{
  "worker_id": "exec-03", "task_id": "semver", "attempt": 1, "suite": "attempt",
  "check_index": 46, "test_name": "test_caret_ranges",
  "outcome": "passed", "duration_ms": 3, "pytest_exit_code": 1
}
```
Note `pytest_exit_code` field is included on both `check_passed` and `check_failed` so Inspector can show per-test outcome alongside overall process exit code transparently (`check_passed` can have `pytest_exit_code: 1` when 3 of 4 pass — task itself not yet verified until exit code 0!).

14. **`check_failed`**
```json
{
  "worker_id": "exec-03", "task_id": "semver", "attempt": 1, "suite": "attempt",
  "check_index": 46, "test_name": "test_caret_ranges",
  "reason": "assertion", "outcome": "failed", "duration_ms": 4, "pytest_exit_code": 1,
  "message": "AssertionError: assert ^0.2.3 rejected 0.3.0 where ... (240 char max)"
}
```
`reason` enum: `"assertion" | "error" | "timeout" | "syntax_error" | "guard_rejected" | "collection_error" | "llm_error" | "skipped" | "budget_exceeded" | "cancelled"`. `outcome` mirrors `reason` for test outcomes (`passed` never appears here) or `"timeout"` etc. `pytest_exit_code` nullable (`null` when pytest never ran: guard/syntax/llm/budget failure). `message` string (≤500 chars; scrubbed on export).

15. **`pytest_finished`** (emitted only when a pytest subprocess actually ran — never on AST guard or LLM failure)
```json
{
  "worker_id": "exec-03", "task_id": "semver", "attempt": 1, "suite": "attempt",
  "exit_code": 1, "timed_out": false, "duration_ms": 612, "passed_count": 3, "failed_count": 1,
  "output_ref": "artifacts/tasks/semver/attempt_1/pytest_output.txt",
  "stdout_tail": "1 failed, 3 passed in 0.04s"
}
```
Reducer stores `pytest_exit_code` and `last_pytest_duration_ms` on current attempt record.

16. **`attempt_finished`** (emitted for every attempt regardless of how it ended — single attempt-level summary)
```json
{
  "worker_id": "exec-03", "task_id": "semver", "attempt": 1,
  "passed_count": 3, "failed_count": 1, "total_checks": 4,
  "outcome": "failed", "duration_ms": 4870
}
```
`outcome` enum: `"passed" | "failed" | "timeout" | "syntax_error" | "guard_rejected" | "collection_error" | "llm_error" | "budget_exceeded" | "cancelled"`. Reducer sets `attempt.status` and `task.attempts_used = max(attempts_used, attempt)`.

17. **`retry_scheduled`**
```json
{
  "worker_id": "exec-03", "task_id": "semver",
  "failed_attempt": 1, "next_attempt": 2,
  "reason": "failed", "failing_tests": ["test_caret_ranges"],
  "delay_ms": 0
}
```
`delay_ms` = real sleep scheduled before retry LLM call (0 in normal path; >0 only if backoff/throttling delay applies). Reducer increments `task.current_attempt`? Keep `attempt` from subsequent `worker_status`/`llm_call_started` (`attempt: 2`) as authoritative; `retry_scheduled` sets `attempts[...]` placeholder or marks attempt `k` status failed and `task.status` remains `"running"` and bumps `lane` amber retry subcaption via `worker_status` (`repairing`) which engine emits right after. Also reducer sets a transient `lane.retry_flash_until_t_ms = event.t_ms + 1500` for amber visual cue (pure state derived from `t_ms` — deterministic under seek!).

18. **`task_finished`**
```json
{
  "task_id": "semver", "worker_id": "exec-03",
  "status": "verified", "passed": 4, "total_checks": 4,
  "verified": true, "attempts_used": 2,
  "total_cost_usd": 0.003012, "total_tokens": 2840, "duration_ms": 9120
}
```
`status` enum: `"verified" | "failed" | "cancelled"`. `passed` is final per-test passed count (from checks state at this point). Note task's `status` may later be downgraded to `"failed"` if clean-room review fails — reducer updates `task.verified` and `task.status` on `review_task_result` with `clean_room_ok == false` and `suite == "review"`.

19. **`cost_updated`** (cumulative authoritative totals — emitted immediately after each `llm_call_finished`)
```json
{
  "cost_usd_total": 0.0384125, "cost_by_model": { "moonshotai/kimi-k3.2-flash": 0.0384125 },
  "tokens": { "input": 24100, "output": 29400, "cached_input": 15200, "reasoning": 9800, "total": 53500 },
  "llm_calls": 27, "exact_cost_ratio": 1.0, "budget_usd": 2.0, "active_llm_limit": 10
}
```

20. **`budget_exceeded`**
```json
{ "budget_usd": 2.0, "spent_usd": 2.0142, "pending_task_ids": ["bloom", "haversine"] }
```

21. **`review_started`**
```json
{
  "candidate_task_ids": ["token_bucket", "sliding_window", "semver"],
  "clean_room": true, "llm_review_enabled": false, "orchestrator_model": null
}
```

22. **`review_task_result`**
```json
{
  "task_id": "semver", "clean_room_ok": true, "clean_room_passed": 4,
  "exit_code": 0, "timed_out": false, "duration_ms": 540,
  "output_tail": "4 passed in 0.03s"
}
```
When `clean_room_ok == false`, engine also emits `check_failed` with `suite: "review"` for each failing test (and `check_passed` with `suite: "review"` for passing ones) right before `review_task_result` so hexagons and task verification reflect clean-room truth.

23. **`review_completed`**
```json
{
  "clean_room_ok_tasks": 17, "total_candidates": 17, "tasks_verified_total": 17,
  "orchestrator_summary": null,
  "root_causes": [],
  "duration_ms": 3410, "orchestrator_cost_usd": 0.0
}
```
`orchestrator_summary` string or `null`; `root_causes` list of `{ "task_id": "...", "summary": "..." }` (empty when `llm_review_enabled=false` — never fabricate triage text when disabled).

24. **`run_completed`** (always final event in file; `stage` top-level `"done"` when `status == "completed"`, else `status` value)
```json
{
  "status": "completed", "wall_time_ms": 38420, "sum_task_durations_ms": 241300,
  "speedup_vs_sum": 6.284, "checks_passed": 72, "tasks_verified": 18, "task_count": 18,
  "first_pass_tasks": 12, "retries_used": 9, "retry_success_tasks": 5,
  "cost_usd": 0.052914, "tokens": { "input": 31200, "output": 39800, "cached_input": 19800, "reasoning": 12400, "total": 71000 },
  "llm_calls": 29, "events_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
}
```
`first_pass_tasks` = tasks verified with `attempts_used == 1`. `retries_used` = Σ `max(0, attempts_used - 1)`. `retry_success_tasks` = tasks verified with `attempts_used > 1`. Reducer on `run_completed` sets `state.wall_time_ms`, `state.totals` (all fields above), `state.status = data.status`, `state.stage = data.status === "completed" ? "done" : data.status`, closes open `lane_segments` at `t_ms`, and `emit` in recorder updates top-level `stage` accordingly before writing (`stage` param for `run_completed` = `"done"` on completed, `"cancelled"`/`"failed"` otherwise).

25. **`run_error`**
```json
{ "message": "Unhandled engine error: RuntimeError(...) (paths sanitized)", "fatal": true }
```
Any unexpected engine exception caught by `RunEngine.run()` wrapper → cancels lanes & active Jobs → resolves remaining unresolved checks with `check_failed` reason `"error"`? `reason` enum above doesn't have `"error"` — add `"error"` to `reason` enum (use `"error"` for generic error & `"collection_error"` for pytest collection issues — update enum list above: `reason` enum = `"assertion" | "error" | "timeout" | "syntax_error" | "guard_rejected" | "collection_error" | "llm_error" | "skipped" | "budget_exceeded" | "cancelled"` — `"error"` already in list! Good.) → emits `run_error` then `run_completed` with `status: "failed"`. Guarantees every run always ends with `run_completed` (single terminal event type for WS stream end & replay duration!). That's an important simplification: **`run_completed` is the ONLY terminal event** — `run_error` (if any) always precedes it. State this invariant.

### 9.3 Recorder rules (`backend/recorder.py`)

- Open `events.jsonl` in append binary mode (`"ab"`, buffering=0 or explicit flush on binary buffered writer — open `"ab"` with default buffering and call `self._fh.flush()` on every line; use `json.dumps(env, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"` single `write` call per line so lines are never interleaved).
- `emit` acquires `asyncio.Lock`, assigns `seq = self.last_seq + 1`, computes `t_ms`, validates `EventAdapter.validate_python({...})` (Pydantic TypeAdapter of discriminated union — validates both outbound on write and inbound in replay/WS tests), serializes once, writes bytes, flushes, tracks `self.byte_offsets[seq]` (start byte offset of each line in file — makes `events_sha256` prefix length and `after_seq` file seeking O(1) trivial!), updates `last_seq` & `last_t_ms`, feeds `state.apply_event` (Python reducer), releases lock, then calls `hub.publish(run_id, env_dict)` (outside lock, non-blocking).
- Keeping `byte_offsets` index in memory lets WS catch-up seek directly to `after_seq + 1` offset on disk and read fixed range `[after_seq, pre_seq]` without scanning whole file! Clean O(1) backfill.
- Also load existing `byte_offsets` & `last_seq` via one-time scan on `RunRecorder.open_existing(run_dir)` for reconnect readers (read-only `EventReader` class separate from writer so WS readers never lock writer — readers just read file bytes up to `pre_seq` using offsets from scan or line iteration up to `pre_seq` — files are <1 MB so reading lines up to `pre_seq` takes <2 ms; no complex offset index needed: `read_events(run_dir, after_seq, upto_seq=None)` iterates lines, `json.loads` with light check on `"seq"` or parse envelope — <3 ms for 2,000 lines).

---

## 10. REST API, WebSocket Protocol & Inspector Parity

### 10.1 REST endpoints (`live` mode — FastAPI)

All JSON responses use `snake_case` field names. `Cache-Control: no-store` on `/api/*`. All POST bodies require `Content-Type: application/json` and validate with Pydantic `extra="forbid"`.
**Path parameter containment (mandatory on all `{run_id}` and `{task_id}` routes + WebSockets):** validate `run_id` against `^\d{8}-\d{6}-[0-9a-f]{4}$` (return `400`/`404` otherwise), validate `task_id` against loaded `pack.tasks` keys, and assert `(RUNS_DIR / run_id).resolve().is_relative_to(RUNS_DIR.resolve())` before touching disk. Rate-limit `POST /api/providers/check` to at most once every 5 seconds, and cap concurrent WebSocket subscribers in `hub` at 16.

| Method & path | Request | Success response (`200` unless noted) | Errors |
| --- | --- | --- | --- |
| `GET /api/health` | — | `{ "ok": true, "app": "exitzero", "version": "1.0.0", "python_version": "3.10.11", "platform": "win32", "active_run_id": null \| "...", "env": "production" }` | — |
| `GET /api/config` | — | `{ "default_executor_model", "default_orchestrator_model", "models": { "<id>": { "label", "short_label", "provider", "context_length", "allowed_efforts", "key_configured": bool, "pricing": { "input_per_m", "output_per_m", "cache_read_per_m", "cache_write_per_m", "source" } \| null } }, "pricing_source": "openrouter_live" \| "fallback_snapshot", "pricing_fetched_at": ISO, "packs": [{ "pack_id": "core-72", "version", "title", "task_count": 18, "check_count": 72, "tasks": [{ "task_id", "title", "tag", "difficulty", "test_names" }] }], "defaults": { "effort": "low", "max_output_tokens": 4096, "budget_usd": 2.0, "concurrency_cap": 10, "lane_count": 10 } }` | — |
| `GET /api/providers/status` | — | `{ "checked_at": ISO, "surfaces": [ { "id": "openrouter" \| "moonshot" \| "pytest_runner" \| "job_objects" \| "ws_stream", "label": "...", "status": "ok" \| "degraded" \| "no_key" \| "gated" \| "unavailable", "detail": "short human string ≤140 chars", "latency_ms": int \| null } ] }` (cached 30s; first call triggers probe synchronously with 6s per-probe timeout) | — |
| `POST /api/providers/check` | `{}` (empty JSON object) | Same as `GET /api/providers/status` with fresh probes | 400 if body non-object |
| `GET /api/runs?limit=50` | query `limit` (1–200, default 50) | `{ "runs": [ RunListItem ] }` where `RunListItem` = `{ "run_id", "status", "pack_id", "pack_hash", "executor_model", "effort", "started_at", "ended_at", "wall_time_ms", "checks_passed", "check_count": 72, "tasks_verified", "task_count": 18, "cost_usd", "retries_used", "retry_success_tasks", "lane_count", "is_active": bool }` — built from local `runs/*/manifest.json` (and `summary.json` / `run_completed` when present), sorted by `started_at` desc. Includes baseline runs (`lane_count: 1`) so baseline comparison selector can find matching real 1-lane runs. | — |
| `POST /api/runs` | `StartRunRequest` (schema below) | **HTTP `202`** `{ "run_id": "20261226-...", "ws_path": "/ws/runs/20261226-..." }` | `409` `{ "detail": "run_already_active", "active_run_id": "..." }`; `422` validation error; `400` `{ "detail": "model_key_missing", "provider": ... }` if provider key env unset — returns clear error before creating run dir |
| `POST /api/runs/{run_id}/cancel` | `{}` | `{ "cancelled": true, "run_id": "..." }` (if run still active; requests cancel & awaits terminal up to 5s before responding — responds after `run_completed(status="cancelled")` persisted so UI immediately gets final state) | `404` unknown run; `409` `{ "detail": "run_not_active", "status": ... }` if already finished |
| `GET /api/runs/{run_id}` | — | `{ "manifest": {...}, "summary": {...} }` (`summary` = current on-disk `summary.json` if present else folded from `events.jsonl` on demand — use fold from `events.jsonl` for live accuracy so cold readers get exact current state!) | `404` |
| `GET /api/runs/{run_id}/events?after_seq=0` | query `after_seq` int ≥0 (default 0) | `{ "run_id": "...", "events": [ <envelope>... ], "last_seq": int, "terminal": bool }` (`events` all persisted envelopes with `seq > after_seq` ordered by `seq`; `last_seq` = highest `seq` returned or `after_seq` if none; `terminal` = `manifest.status` in completed/cancelled/failed) | `404` |
| `GET /api/runs/{run_id}/events.jsonl` | — | `text/plain; charset=utf-8` raw recorded JSONL download (Content-Disposition attachment `exitzero-<run_id>.jsonl`) — local transparency & forensic proof | `404` |
| `GET /api/runs/{run_id}/inspector/overview` | — | `OverviewInspector` JSON from `build_overview_inspector(run_dir)` (§10.4) | `404` unknown run (valid while run active — reflects partial progress live!) |
| `GET /api/runs/{run_id}/inspector/tasks/{task_id}` | — | `TaskInspector` JSON from `build_task_inspector(run_dir, task_id)` (§10.4) — valid for any in-progress attempt too (returns completed attempts so far + `in_progress` attempt info if mid-attempt) | `404` unknown run or unknown `task_id` |
| `GET /api/bench` | — | `BenchData` JSON from `build_bench_summary` over local `runs/` matching current `core-72` `pack_hash` (§10.5) | — |

`StartRunRequest` Pydantic model (`extra="forbid"`):
```python
class PromptOptionsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spec: Literal[True] = True
    sig: bool = True
    trace: bool = True

class StartRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pack_id: str = "core-72"                        # must exist in loaded packs whitelist (v1: core-72)
    model: str                                     # must be key in config/models.json "models"
    effort: Literal["low", "high", "max"] = "low"   # also checked against model allowed_efforts
    max_output_tokens: int = Field(4096, ge=1024, le=16384)
    budget_usd: float = Field(2.0, gt=0, le=25.0)
    concurrency_cap: int = Field(10, ge=1, le=10)
    llm_review: bool = False
    orchestrator_model: str | None = None          # if llm_review true & None -> default_orchestrator_model; validated in allowlist
    cache_ttl: Literal["5m", "1h"] = "5m"
    prompt_options: PromptOptionsIn = Field(default_factory=PromptOptionsIn)
    baseline_run_id: str | None = None             # optional explicit 1-lane baseline run ID for comparison bar
```
**`lane_count` is NOT a field on `StartRunRequest`** — server hardcodes `lane_count = 10` for HTTP-initiated runs so the 10-lane HUD invariant is never violated. Only CLI (`python -m backend.cli run --lanes 1 ...`) passes custom `lane_count` to `RunEngine` for sequential baseline recordings. Also `base_url` / `api_key` fields are rejected via `extra="forbid"` (anti-SSRF). Reject if another run is active via `asyncio.Lock` around check-and-create in `EngineManager.start_run` (atomic check-and-set — no TOCTOU race if two browser tabs click Start simultaneously: second gets `409`).

Matching real sequential baseline lookup (for `AssemblePanel` bar A): frontend reads `baseline_run_id` from `run_started`/`manifest` if set; else `DataSource.listRuns()` finds runs with same `pack_hash`, `executor_model == run config model`, `effort`, `lane_count === 1`, `status === "completed"` (and matching `max_output_tokens` if stored in `RunListItem` — add `max_output_tokens` to `RunListItem`), picks most recent; displays `Sequential measured (1 lane)` with speedup `baseline.wall_time_ms / current.wall_time_ms` once current finishes. If none found, bar A uses `state.sum_task_durations_ms` labeled `Σ task durations (equiv. 1-lane)`. Both exact and clickable (clicking Bar A opens baseline run in replay mode!). Add `baseline` resolution into selector `selectBaselineComparison(state, allRuns)`.

### 10.2 WebSocket protocol (`WS /ws/runs/{run_id}?after_seq=N`)

Query params: `after_seq` (int ≥0, default `0`). `run_id` must exist on disk (`404` / close `4404` before accept if unknown).

Server-side frames (all JSON text frames):
1. First frame after accept: `{ "control": "hello", "run_id": "...", "last_seq": <pre_seq> }` (`pre_seq` = persisted high-water mark at subscribe time).
2. Backfill frames: raw run envelopes from `events.jsonl` with `after_seq < seq <= pre_seq` in `seq` order (identical dict shape to live events — client treats any JSON without `"control"` key as a run event envelope).
3. Live frames: run envelopes published after `pre_seq` with `seq > last_sent_seq` (enforced by `last_sent_seq` tracker so even if hub delivered something ≤`pre_seq` during subscribe, duplicates never sent).
4. Heartbeat: if no frame sent for 15s while run active → `{ "control": "ping", "t_ms": <server clock ms> }` (client replies `{ "control": "pong" }` or ignores; client sends `{ "control": "ping" }` every 20s and server replies `{ "control": "pong" }`).
5. Terminal frame: when `run_completed` has been sent (either in backfill or live), server sends `{ "control": "end", "status": "completed"|"cancelled"|"failed", "last_seq": <final seq> }` and closes WebSocket with code **`4000`** and reason `"run terminal"`.
6. Overflow / slow client: per-subscriber `asyncio.Queue(maxsize=1000)`; `hub.publish` uses `put_nowait` — on `QueueFull` hub marks subscriber dead, removes it, and WS loop closes socket with code **`1013`** (`try again later`). Client on close code `1013` (or any close except `4000` while local run status still `"running"`) triggers reconnect sequence with exponential backoff `0.25s, 0.5s, 1s, 2s, 5s` (cap 5s): first `GET /api/runs/{run_id}/events?after_seq=<client last_seq>` (applies sorted envelopes, dedup `seq <= last_seq`), checks `terminal` flag — if `terminal` and client saw `run_completed`, switch to normal finished state (no red error badge — run finished cleanly even though socket dropped at the very end!); else open new WS with updated `after_seq`. While disconnected and run not known terminal, ModeBadge shows red `DISCONNECTED` and wires pause active flow (because `active_calls` is stale — on disconnect client marks `stream_connected = false` in UI store and `WireCanvas` treats flow rate as 0 while `stream_connected === false` and `mode === "live"`! Clean honesty rule — no glowing "live" activity while feed is cut).

Client sends optional `{ "control": "ping" }` → server replies `{ "control": "pong" }`. Any other client message → ignored (no client→server command channel over WS; control stays over REST POST where Origin/content-type checks apply uniformly).

### 10.3 Shared inspector builders (`backend/inspectors.py`)

Three pure functions reading a run directory from disk:
- `build_task_inspector(run_dir: Path, task_id: str) -> dict`
- `build_overview_inspector(run_dir: Path) -> dict`
- `build_bench_summary(run_dirs: list[Path]) -> dict` (aggregates recorded runs grouped by `executor_model` — filtered to `pack_id == "core-72"`; grouped by `(model, pack_hash)` or per model on latest pack_hash — keep simple: `bench` uses runs with current `core-72` `pack_hash` if available else all `core-72` runs and labels `pack_hash` short prefix; specify `build_bench_summary(run_dirs, pack_hash: str | None = None)` filters to matching `pack_hash` when provided so apples-to-apples).

FastAPI endpoints in `server.py` call these functions **directly** and return their dicts. The static exporter in `export.py` calls **the exact same functions** on the same `run_dir`, then passes results through `scrub_value()` + size caps and writes static JSON files. **Parity by construction** — there is only ONE implementation of inspector data assembly, shared by live HTTP and static export.

### 10.4 `TaskInspector` and `OverviewInspector` exact schemas

`TaskInspector`:
```json
{
  "schema_version": 1,
  "run_id": "20261226-143012-a7f2",
  "task_id": "semver",
  "tag": "SEMVER",
  "title": "Semantic version parser & ranges",
  "signature": "def parse_version(s: str) -> tuple[int, int, int]: ...\ndef satisfies(version: str, spec: str) -> bool: ...",
  "spec_prompt": "<full spec prompt text>",
  "test_names": ["test_strict_parse", "test_precedence", "test_caret_ranges", "test_tilde_ranges"],
  "check_indices": [44, 45, 46, 47],
  "attempts": [
    {
      "attempt": 1,
      "worker_id": "exec-03",
      "model": "moonshotai/kimi-k3.2-flash",
      "effort": "low",
      "status": "completed",
      "outcome": "failed",
      "passed_count": 3,
      "failed_count": 1,
      "checks": [
        { "test_name": "test_strict_parse", "outcome": "passed", "reason": null, "duration_ms": 2, "message": null },
        { "test_name": "test_precedence", "outcome": "passed", "reason": null, "duration_ms": 1, "message": null },
        { "test_name": "test_caret_ranges", "outcome": "failed", "reason": "assertion", "duration_ms": 3, "message": "AssertionError: ..." },
        { "test_name": "test_tilde_ranges", "outcome": "passed", "reason": null, "duration_ms": 1, "message": null }
      ],
      "code": "<full solution.py source string or empty string>",
      "code_sha256": "b5d4045c...",
      "diff_from_prev": "--- (empty)\n+++ attempt_1/solution.py\n@@ ...",
      "pytest_output": "<stdout+stderr text, head 6KB + tail 18KB capped>",
      "pytest_exit_code": 1,
      "timed_out": false,
      "pytest_duration_ms": 612,
      "prompt": "<exact user prompt text sent (system prompt shown separately in system_prompt field) or null if guard failed before call? always set to actual prompt sent>",
      "system_prompt": "<system prompt text sent on this attempt>",
      "tokens": { "input": 900, "output": 1100, "cached_input": 600, "reasoning": 250 },
      "cost_usd": 0.00158,
      "cost_source": "provider_reported",
      "latency_ms": 4210,
      "ttft_ms": 680,
      "provider_request_id": "gen-...",
      "finish_reason": "stop",
      "http_retries": 0,
      "param_fallbacks": [],
      "ast_guard": { "passed": true, "errors": [] },
      "extract_method": "fence",
      "started_t_ms": 12040,
      "ended_t_ms": 16910,
      "duration_ms": 4870
    }
  ],
  "best_attempt": 2,
  "review": {
    "clean_room_ok": true,
    "clean_room_passed": 4,
    "exit_code": 0,
    "timed_out": false,
    "duration_ms": 540,
    "checks": [ { "test_name": "...", "outcome": "passed", "duration_ms": 2 } ],
    "output": "<clean-room pytest output text (capped same rule)>"
  },
  "totals": { "cost_usd": 0.003012, "tokens_total": 2840, "duration_ms": 9120, "attempts_used": 2 }
}
```
Notes on `TaskInspector`:
- `review` is `null` if clean-room review not yet run for this task (or task not verified — then `review` = `{ "clean_room_ok": false, "clean_room_passed": null, "exit_code": null, "timed_out": false, "duration_ms": 0, "checks": [], "output": "", "skipped_reason": "task_not_verified_in_attempts" }` — add optional `skipped_reason` field or keep `review: null` and UI shows `"Not eligible for clean-room review (task did not pass attempt loop)"` when `totals.attempts_used > 0` and task never verified — simpler: `review` is `null` until review completes and UI uses `attempts` outcomes to explain). Specify `review: null` means no clean-room result available.
- For an attempt still in progress (live view while LLM/pytest running), append its partial entry with `"status": "in_progress"`, available fields populated so far and `null` for unavailable (`pytest_exit_code: null`, `code` = last written code if already written else `""`) — Inspector updates live via polling that open task's inspector endpoint every 1s while inspector is open on an active run! Nice touch: **InspectorDrawer polls `getTaskInspector` every 1000ms while open on a live running task** so user watching an attempt sees code & diff appear as soon as generated and pytest results the moment tests finish. In `static-replay` (and local Replay mode) **no polling** — uses cached static JSON (for local replay scrubbing, inspector shows state of latest completed attempt up to current replay `clockMs` by filtering `attempts` to `ended_t_ms <= clockMs` client-side! **Replay-time inspector consistency rule:** when replay `clockMs` is before an attempt's `ended_t_ms`, Inspector filters `taskInspector.attempts` to `a.ended_t_ms !== null && a.ended_t_ms <= clockMs` (plus shows `in_progress` placeholder if an attempt's `started_t_ms <= clockMs` hasn't ended yet!) so scrubbing backward never shows future code/test results in Inspector! Implement pure helper `filterInspectorAtTime(taskInspector, clockMs)` in `utils/` — critical honesty detail so time-travel scrubbing never leaks the future! Same for `overview` inspector: derive from live `state` when in replay mode rather than fetching full-run `overview.json` for current numbers — **Inspector Overview tab reads live `RunState` + `plan`/`review` data from `RunState`** so Overview always matches the current clock time in both live & replay; `overview.json` static file provides static run metadata + `llm_calls` list (which `filterCallsAtTime(calls, clockMs)` also filters to `ended` calls or `started_t_ms <= clockMs`)! Specify `overview.json` `llm_calls` entries include `started_t_ms` and `ended_t_ms` so time filtering works identically).

`OverviewInspector`:
```json
{
  "schema_version": 1,
  "run_id": "20261226-143012-a7f2",
  "status": "completed",
  "stage": "done",
  "started_at": "2026-12-26T14:30:12.104Z",
  "ended_at": "2026-12-26T14:30:50.524Z",
  "wall_time_ms": 38420,
  "sum_task_durations_ms": 241300,
  "manifest": { "<scrubbed manifest object>" },
  "plan": { "<plan_created.data or null>" },
  "review_summary": { "<review_completed.data or null>" },
  "budget_events": [],
  "throttle_summary": { "throttle_count": 1, "total_throttled_ms": 2000, "by_scope": { "http_429": 1 } },
  "tasks_summary": [
    { "task_id": "semver", "tag": "SEMVER", "title": "...", "verified": true, "attempts_used": 2, "best_attempt": 2, "final_passed_count": 4, "cost_usd": 0.003012, "duration_ms": 9120, "worker_ids": ["exec-03"] }
  ],
  "checks_summary": { "passed": 72, "failed": 0, "total": 72 },
  "cost": { "<state.cost object>" },
  "llm_calls": [
    {
      "call_id": "call-0001-a1", "worker_id": "exec-01", "task_id": "cron_next", "attempt": 1,
      "purpose": "code", "model": "moonshotai/kimi-k3.2-flash",
      "input_tokens": 920, "output_tokens": 1010, "cached_input_tokens": 0,
      "cost_usd": 0.001488, "cost_source": "provider_reported",
      "latency_ms": 3980, "ttft_ms": 540, "provider_request_id": "gen-...",
      "started_t_ms": 210, "ended_t_ms": 4190
    }
  ],
  "provenance": {
    "events_sha256_raw_prefix": "e3b0...",
    "exported_events_sha256": null,
    "event_count": 512,
    "scrubbed_for_public": false,
    "scrub_stats": null
  }
}
```
`overview.json` in static bundle is also scrubbed. Its `manifest` and `provenance.exported_events_sha256` match static `manifest.json` (set `provenance.exported_events_sha256` on overview dict before serialization — hash is of `events.jsonl` only, so no circular hash).

### 10.5 `bench.json` & `DataSource.getBench()`

`build_bench_summary(run_dirs, pack_hash=None)` returns:
```json
{
  "pack_id": "core-72",
  "pack_hash": "9f3c2a1b...",
  "generated_from": "local_recorded_runs",
  "models": [
    {
      "model": "deepseek/deepseek-v4.1-flash-1214",
      "short_label": "ds-v4.1-flash",
      "n_runs": 3,
      "median_checks_passed": 71,
      "mean_checks_passed": 70.67,
      "median_tasks_verified": 18,
      "mean_cost_usd": 0.00412,
      "median_wall_time_ms": 31200,
      "mean_first_pass_pct": 78.0,
      "task_pass_matrix": [
        { "task_id": "token_bucket", "pass_rate": 1.0 },
        { "task_id": "semver", "pass_rate": 0.67 }
      ],
      "run_ids": ["20261226-...", "20261226-...", "20261226-..."],
      "latest_run_id": "20261226-..."
    }
  ]
}
```
`task_pass_matrix` = per-task fraction of runs (out of this model's `n_runs`) where task `verified` after review (`0.0`..`1.0` float rounded 3) — cell color alpha/mix maps real pass rate. On local `live` app, `GET /api/bench` calls `build_bench_summary` on local `runs/*` filtered to current pack's `pack_hash` (or across recorded runs matching `core-72` latest pack hash — response includes `pack_hash` shown in tooltip `pack hash 9f3c2a…`). On `static-replay` site, `StaticFileSource.getBench()` fetches `replays/bench.json` produced by the exact same `build_bench_summary` over **the exported runs only** (so every bar's `run_ids` on the public site correspond to replays visitors can actually open from the gallery — clicking a model's `run_ids[0]` loads that heat replay!). Clicking `bench` bar with `run_ids` loads `run_ids[0]` replay (or cycles through `run_ids` on repeated clicks — nice touch: click bar to cycle through its `n` recorded heats!).

---

## 11. Frontend Transport Abstraction & Replay Engine

### 11.1 TypeScript transport contracts (`frontend/src/transport/types.ts`)

Single source for ALL inspector types & `RunState` types — shared between `live`, local `replay`, and `static-replay` (no view component ever calls `fetch` directly — components read Zustand store and call controller actions).

```ts
export interface Capabilities {
  canExecute: boolean;        // true only for LiveDataSource on localhost backend
  canStreamLive: boolean;     // true only for LiveDataSource
  isStaticFiles: boolean;     // true for StaticFileSource
}

export interface RunListItem { /* exact fields from GET /api/runs §10.1 */ }

export interface DataSource {
  readonly mode: 'live' | 'static-replay';
  readonly capabilities: Capabilities;
  getHealth(): Promise<{ ok: boolean; python_version: string; platform: string; active_run_id: string | null }>;
  getConfig(): Promise<AppConfig>;
  getProvidersStatus(): Promise<ProvidersStatus>;
  checkProviders(): Promise<ProvidersStatus>;
  listRuns(): Promise<RunListItem[]>;           // live: local runs; static: mapped from replays/index.json entries
  getRunManifest(runIdOrSlug: string): Promise<RunManifest>;
  getEvents(runIdOrSlug: string, afterSeq?: number): Promise<{ events: RunEnvelope[]; last_seq: number; terminal: boolean }>;
  getTaskInspector(runIdOrSlug: string, taskId: string): Promise<TaskInspector>;
  getOverviewInspector(runIdOrSlug: string): Promise<OverviewInspector>;
  getBench(): Promise<BenchData>;
}

export interface LiveDataSource extends DataSource {
  readonly mode: 'live';
  startRun(req: StartRunRequest): Promise<{ run_id: string; ws_path: string }>;
  cancelRun(runId: string): Promise<void>;
  subscribeLive(
    runId: string,
    afterSeq: number,
    handlers: {
      onEnvelope: (ev: RunEnvelope) => void;
      onControl: (msg: Record<string, unknown>) => void;
      onClose: (code: number, reason: string) => void;
      onError: () => void;
    }
  ): () => void;   // returns close/unsubscribe function
}
```

### 11.2 Endpoint ↔ static file mapping (`LiveApiSource` vs `StaticFileSource`)

| `DataSource` method | `LiveApiSource` (`live` mode, relative URL) | `StaticFileSource` (`static-replay`, `${BASE_URL}` prefix) |
| --- | --- | --- |
| `getHealth()` | `GET /api/health` | Synthetic static descriptor derived from `replays/index.json` build info (returns `{ ok: true, python_version: index.python_version ?? "3.10", platform: "static-replay", active_run_id: null }` — no network to `/api`) |
| `getConfig()` | `GET /api/config` | Reads from bundled `replays/site-config.json` exported by `export.py` (contains `models` pricing snapshot from included runs, `packs` metadata for `core-72` from included manifest `tasks`, `defaults` — all scrubbed! Add `replays/site-config.json` to static bundle root list in §13.2) |
| `getProvidersStatus()` / `checkProviders()` | `GET` / `POST /api/providers/...` | `checkProviders()` returns same as `getProvidersStatus()` — surfaces built locally in frontend as static honest rows: `{ id: "static_host", status: "ok", detail: "Static files over HTTPS — no backend connected" }`, `{ id: "local_executor", status: "unavailable", detail: "Code execution runs locally only — click Run locally" }`. No fake green "live provider" dots on public site. |
| `listRuns()` | `GET /api/runs` (`RunListItem[]`) | `GET ${BASE}replays/index.json` mapped into `RunListItem` shape from precomputed summary fields stored in `index.json` entries (`run_id`, `slug`, `status`, `executor_model`, `wall_time_ms`, `checks_passed`, `cost_usd`, etc.) |
| `getRunManifest(idOrSlug)` | `GET /api/runs/{id}` → `.manifest` | `GET ${BASE}replays/${slug}/manifest.json` (resolves `runIdOrSlug` by matching `slug` first, then `run_id` inside `index.json` — enables deep links by either slug or raw run ID) |
| `getEvents(idOrSlug, afterSeq=0)` | `GET /api/runs/{id}/events?after_seq=` | `GET ${BASE}replays/${slug}/events.jsonl` (`fetch` once per slug, cached `Promise<string>` in a Map so repeat loads/reconnects never re-download; parse text `.split("\n")` skipping empty last line `JSON.parse`, filter `e.seq > afterSeq` → `{ events, last_seq, terminal: true }` — static replays are always complete recorded runs) |
| `getTaskInspector(idOrSlug, taskId)` | `GET /api/runs/{id}/inspector/tasks/{taskId}` | `GET ${BASE}replays/${slug}/tasks/${taskId}.json` (cache `Promise<TaskInspector>` per `slug/taskId` — repeated hex clicks instant) |
| `getOverviewInspector(idOrSlug)` | `GET /api/runs/{id}/inspector/overview` | `GET ${BASE}replays/${slug}/overview.json` (cached promise per slug) |
| `getBench()` | `GET /api/bench` (new route calling `build_bench_summary` over local runs — add to §10.1 table during `P3-T7`) | `GET ${BASE}replays/bench.json` |
| `startRun` / `cancelRun` / `subscribeLive` | `POST /api/runs`, `POST .../cancel`, `new WebSocket(`${wsProto}//${location.host}/ws/runs/${runId}?after_seq=${afterSeq}`)` | Not present (`capabilities.canExecute = false`, `canStreamLive = false`) |

`wsProto` = `location.protocol === "https:" ? "wss:" : "ws:"`. Works on `localhost`, `127.0.0.1`, and Vite proxy `localhost:5173` automatically.

### 11.3 Controller modes (`replay/controller.ts` + Zustand `uiStore`)

One top-level UI state `connectionMode`:
- `"live"` — `LiveApiSource` active; subscribes WS to active run when a run is started or user clicks "Watch live" on an active run from `listRuns()`.
- `"replay"` — playback driven by `ReplayEngine` over pre-fetched `RunEnvelope[]`; data fetched via `source.getEvents`, `source.getTaskInspector`, `source.getOverviewInspector` (works for both `LiveApiSource` on localhost recorded runs AND `StaticFileSource` on public site — **identical code path, identical components**).
- Transition rules:
  - Entering `"replay"`: close any open live WebSocket, stop live provider polling, fetch full events (`after_seq=0`) for selected run, sort by `seq` (assert contiguous `1..N` — throw clear error banner if gap in file), set `runState = foldEvents(events, durationMs)` (or `initialState` then `seek(0)` / `seek(startAtMs)` from URL `t` param), create `ReplayEngine`.
  - Entering `"live"`: dispose `ReplayEngine` (cancel RAF), reset `runState` to idle empty state (or hydrate active run by folding `/events` from 0 then `subscribeLive(afterSeq=last_seq)`), resume live provider status polling every 15s.
  - Public static build (`import.meta.env.VITE_APP_MODE === 'static-replay'`): forced `mode: 'static-replay'` source, `connectionMode` always `"replay"`; on boot `getConfig()` (static), `listRuns()` (`index.json`), auto-select `index.json.featured_slug` (or URL `?replay=<slug>`), load events, `seek(tParam ?? 0)` and autoplay unless `?autoplay=0`. Deep link update: on pause/scrub/`seek` update URL via `history.replaceState(null, '', '?replay=' + slug + '&t=' + Math.round(clockMs))` (while playing update only every 2000ms so history/bar isn't churned 60×/s — `replaceState` doesn't add history entries anyway).

### 11.4 `ReplayEngine` exact math & controls

State exposed to UI: `{ clockMs: number, durationMs: number, playing: boolean, speedMode: '0.5'|'1'|'2'|'4'|'fit', effectiveRate: number }`.

- `durationMs` = `run_completed.data.wall_time_ms` (fallback max `event.t_ms` if file truncated).
- Internal: `events` sorted by `t_ms` non-decreasing (they are already non-decreasing in `seq` order because recorder clamps `t_ms`; keep `seq` order and binary-search on precomputed non-decreasing `t_ms` prefix array — since `t_ms` is non-decreasing across `seq`, binary search on `events.map(e => e.t_ms)` works directly!).
- **RAF tick (only scheduled while `playing === true`):**
  `now = performance.now()`, `dtWall = Math.min(250, now - lastNow)` (clamp `dtWall` to 250ms so switching browser tabs and returning doesn't jump 30 seconds instantly — standard media player behavior!), `clockMs = Math.min(durationMs, clockMs + dtWall * effectiveRate)`.
  Find `targetIdx` = count of events with `t_ms <= clockMs` via binary search. Apply events from `appliedCount` to `targetIdx` in **one** `store.applyBatch(newEvents, newClockMs)` call (one Zustand set per animation frame max). Set `appliedCount = targetIdx`. If `clockMs >= durationMs` → `playing = false`, cancel RAF.
- **`seek(ms)` (scrubber drag, click marker, `nextRetry`):**
  `clockMs = clamp(ms, 0, durationMs)`; compute `targetIdx` via binary search; compute full state via `foldEvents(events.slice(0, targetIdx), clockMs)` and **replace** store `runState` wholesale (plus set `uiStore.replayClockMs = clockMs`); set `appliedCount = targetIdx`. Folding ≤3,000 small events takes ~2–5 ms in JS — imperceptible during scrub.
  - Note `runState.t_ms`: after `applyEvent` on last event `t_ms <= clockMs`, override display clock separately (`uiStore.clockMs` / `ReplayEngine.clockMs`) so HUD wall timer shows smooth `clockMs` while events applied remain exact up to `clockMs`. In live mode, display clock = `runState.t_ms + (status === 'running' ? performance.now() - lastEventPerfTime : 0)`. Selectors read `clockMs` from store for timers/telemetry horizon (and for `filterInspectorAtTime`), so replay scrubbing and live ticking share one selector interface!
- **Controls UI (`ReplayBar` above bottom command bar when `connectionMode === 'replay'`):**
  - Play/Pause button (`Space` shortcut when not typing in `<input>` — great for recording!).
  - Speed buttons: `0.5×`, `1×`, `2×`, `4×`, and **`FIT 45s`** (`speedMode='fit'`, `effectiveRate = durationMs / 45000`, label shows `FIT 45s` and small mono readout `rate 1.42×` — never hides time compression). Clicking `1×` sets `effectiveRate = 1` exactly.
  - Range slider `min=0 max=durationMs value=clockMs` (scrubbing calls `engine.seek(Number(e.target.value))` on input; pause while dragging optional — keep playing state unchanged, `seek` works while playing too since `appliedCount` resets).
  - Tick markers rendered under slider track from real events: amber ticks at `retry_scheduled` `t_ms`, red ticks at first `check_failed` of each task `t_ms` (optional, cap 30 ticks), blue tick at `review` `stage_changed` `t_ms`, emerald tick at `run_completed` `t_ms`. Deterministic from events array.
  - `⏭ retry` button: find first `retry_scheduled` with `t_ms > clockMs + 200` → `seek(Math.max(0, ev.t_ms - 1200))` and set `playing = true`. If no later retry, find `stage_changed` to `review` → jump 1s before review. Disabled (dim) if run has no retries/review left ahead.
  - Time readout mono: `t 12.40s / 38.42s` (recorded time scale, not wall-clock playback elapsed).

---

## 12. Bezier Wire & Dot-Matrix Rendering (`WireCanvas.tsx`, Canvas 2D)

Referenced from `PLAN.md` §5. All animation state lives in an imperative `WireEngine` class (plain TS object stored in a `useRef`), **never in React state per frame**.

### 12.1 Geometry & anchors

- `<canvas className="wire-canvas">` absolutely positioned inside the center dispatch stage container (`pointer-events: none`, `z-index` above background panel and **behind** worker row text pills via stacking contexts — set rows `position: relative; z-index: 2` with row background `rgba(10,12,16,0.86)` so labels stay crisp while wires pass behind/around them, glowing segments visible in the gaps and gutters just like video). Wire endpoints are in left gutter (dispatch hub → row left port) and right gutter (row right port → merge hub) so wires never cross text.
- Explicit DOM anchor elements:
  - `data-anchor="dispatch-hub"` (small hex node at top-left gutter of center column, labeled `DISPATCH`)
  - `data-anchor="lane-in-{lane_index}"` (`0..9`, tiny left port dot on each worker row)
  - `data-anchor="lane-out-{lane_index}"` (`0..9`, tiny right port dot on each worker row)
  - `data-anchor="merge-hub"` (hex node on right gutter, labeled `MERGE`)
- Coordinate conversion: `StageFrame` exposes `scale` via React context. On `measure()` (called on mount, `ResizeObserver` on center container, stage mode change, and font load `document.fonts.ready.then(measure)`):
  For each anchor element, `r = el.getBoundingClientRect()`, `c = canvasWrap.getBoundingClientRect()`:
  `x = (r.left - c.left) / scale` (for right-side ports use `r.right - c.left`, center y `(r.top + r.bottom)/2 - c.top`).
  Store points in **virtual stage coordinates** and set canvas pixel size = `virtualWidth * dpr × virtualHeight * dpr` with `ctx.setTransform(dpr, 0, 0, dpr, 0, 0)` (`dpr = min(window.devicePixelRatio || 1, lowFx ? 1.25 : 2)`). Everything drawn in crisp virtual coordinates regardless of monitor DPI or window size.

### 12.2 Curve math & glow rendering without `shadowBlur`

- Cubic bezier from `P0` to `P3`: `C1 = (P0.x + 0.48*dx, P0.y)`, `C2 = (P3.x - 0.48*dx, P3.y)` where `dx = max(30, P3.x - P0.x)`.
- Precompute `LUT_SIZE = 64` points per curve `(x, y)` via closed-form cubic bezier polynomial (0.4 ms total for 20 curves — no DOM `getPointAtLength` calls per frame). Build two `Path2D` objects per curve (cached; rebuild only on `measure()`).
- Per frame draw:
  1. `ctx.clearRect(0, 0, w, h)`.
  2. **Base dim topology** (always visible, low alpha): all 20 `Path2D` stroked once `strokeStyle = "rgba(46,124,246,0.13)"`, `lineWidth = 1`.
  3. **Active wire glow** (only for wires with activity level `a > 0.01` — compute per-wire `activity` and `glowColor` from engine model updated from store/events; decay factors applied with `dt`): draw 3 passes with `lineCap = "round"`:
     - pass 1 `lineWidth = 7`, alpha `0.06 * a`
     - pass 2 `lineWidth = 3.5`, alpha `0.18 * a`
     - pass 3 `lineWidth = 1.4`, alpha `0.85 * a`
     Color hex per current wire mode (`#2E7CF6` normal, `#F5A623` repair, `#26D07C` pass pulse, `#FF4D5E` fail flash — convert hex to `rgba(r,g,b,alpha)` once per frame per color, not per wire).
  4. **Particles (`globalCompositeOperation = "lighter"`):** particles stored in preallocated struct-of-arrays (`Float32Array(MAX * 6)` for `laneIdx, dir, s, speed, size, kind`) or fixed pool of 600 plain objects recycled via free-list (600 objects is tiny — simple pool fine). Position via LUT interpolation `u = s / length` → index `i = min(62, floor(u*63))`, `f = u*63 - i`, linear interp between `pts[i]` and `pts[i+1]`. Draw bright core circle (`radius` 1.4–2.6) + one halo circle (`radius*2.6`, alpha 0.18) — fast filled arcs (`ctx.beginPath(); ctx.arc(...)`) or pre-rendered offscreen 32×32 radial-gradient sprite canvas drawn with `ctx.drawImage(sprite, x-8, y-8, 16, 16)`! **Pre-rendered glow sprites via `drawImage` are 10× faster than 1,000 radial gradients per frame and look better than strokes** — use 3 pre-rendered sprite canvases (blue, amber, emerald — plus red sprite for failures = 4 sprites) created once at init. Then per particle just `ctx.drawImage(sprite, x - size/2, y - size/2, size, size)` — guaranteed locked 60fps.

### 12.3 Event → wire activity mapping (pure adapter class `WireEventBridge`)

`WireEventBridge` receives every applied event envelope (fed from controller/store in exact event application order — both live and replay!). **Important replay pause/seek behavior:** wire bridge needs to distinguish "live advancing playback" vs "seek jump":
- During normal play (live events or `ReplayEngine` forward ticks): call `bridge.onEvent(ev, clockMs)` for each newly applied event → spawns packets/pulses.
- On `seek()` / backward scrub / replay reset: call `bridge.syncToState(state, clockMs)` which **clears all particles** and rebuilds steady-state wire activity purely from `active_calls` and current `lane` phases at `clockMs` (so scrubbing to `t=20s` immediately shows the correct wires glowing for tasks actively generating at 20s, with **zero fake leftover packets** and no burst spam of 200 past events!). During paused replay: `dt = 0` for particle motion (freeze frame completely — video pause actually freezes motion!) — set `bridge.paused = true` when `connectionMode === 'replay' && !replayEngine.playing` so pausing freezes packets mid-air like a paused video! (Live mode never freezes ambient glow decay when `status === 'running'` — `dt` real frame delta; when live run `done`, wires gently decay to dim topology.)
- Steady per-frame activity derived from `state.active_calls` + lane phases:
  - Left wire for lane `i` active (blue) if any `active_calls` entry has `worker_id == lane_i` and `purpose` in `("code", "repair")` — or lane `phase` is `generating`/`repairing` and `status === 'running'` (covers non-stream fallback where progress is quiet; still real because LLM HTTP request is in flight). Flow spawn rate (`particles/sec`) = `5` base while active, modulated by real `chars_per_sec` if `worker_progress` reported recently (`min(30, chars_per_sec / 120)`), else `10`.
  - Left wire amber mode if lane `phase === 'repairing'` (repair call in flight — tint amber).
  - Right wire active blue `testing` while lane `phase === 'testing'` (pytest subprocess running) with low flow rate `4/s`.
  - Right wire burst pulses on `check_passed` (spawn `min(4, 2)` → spawn `3` bright emerald-blue sprites + set right wire emerald flash decay 500ms), `check_failed` (spawn 2 red sprites + red flash decay 350ms), `review_task_result` `clean_room_ok` (spawn 5 emerald sprites + emerald glow 800ms).

### 12.4 Dot-matrix panels (Canvas or SVG — pick simple deterministic)

- **Orchestrator 10×48 telemetry matrix:** `<canvas>` 10 rows × 48 cols square/rounded-square dots (spacing ~6px in virtual stage). Rendered inside a memoized component that redraws only when `state.lane_segments` reference changes OR `clockMs` bucket index changes (`Math.floor(clockMs / horizonMs * 48)` — so redraw happens ≤48 times over entire run, not 60 times/sec!). Compute horizon `H = max(durationMs || clockMs || 30000, 30000)`. For bucket `b`, sample time `ts = (b + 0.5) / 48 * H`, find lane segment containing `ts` (two-pointer or binary search over sorted segments — 10 segments per lane tiny), color cell by `segment.phase/status` at `ts` (`idle`/`done` dim blue/gray, `generating` electric blue, `testing` cyan-blue, `repairing` amber, `failed` red, `done` soft emerald tint on completed work segment? Keep `done` dim blue-gray so emerald reserved strictly for verified checks — consistent color semantics!). Buckets beyond current `clockMs` when running are drawn dim outline (future not yet lived — honest!).
- **Tokens 96-cell call matrix:** pure inline SVG `<rect>`s (96 static rects, `React.memo`, re-renders only when `state.recent_calls` reference changes — at most ~30–50 times per run, trivial). Cell `k` maps `state.recent_calls[k]` (up to 96 entries from `RunState` §5.4 — fully local state, no extra fetch needed in either live or replay!): color = `ok === false` → red `#FF4D5E`; else `purpose === 'repair'` → amber `#F5A623`; else blue `#2E7CF6`. Opacity/height = `0.35 + 0.65 * min(1, output_tokens / 2500)` (scaled by real output tokens of that call). Empty slots dim hairline. Hover tooltip from `state.recent_calls[k]` (call ID, model, tokens, cost, latency, `t` timestamp). Click cell (when `task_id` non-null) → `openInspector(task_id, { tab: 'cost', callId })`.

---

## 13. Public Export & Privacy Scrubbing Pipeline (`backend/scrub.py`, `backend/export.py`)

### 13.1 Scrub invariants

1. `scrub_text(s: str, ctx: ScrubContext) -> str` and `scrub_value(v: Any, ctx) -> Any` (recurses dict values & list items; **never mutates dict keys, numbers, booleans, or nulls** — keys are fixed schema keys, and numeric `t_ms`/`seq`/`cost_usd` must survive byte-identical so replay timing & metrics never change!).
2. `scrub_value` preserves structure length (`len(events)` identical, `seq` order identical). Reducer folded on exported `events.jsonl` produces identical `checks` statuses, `cost`, `lanes` statuses, and `tasks` verification flags as raw run (golden parity test asserts this!).
3. Placeholders: `<RUN>`, `<PROJECT>`, `<HOME>`, `<LOCAL_USER>`, `<AUTHOR>`, `<EMAIL>`, `<HOST>`, `<TMP>`, `<REDACTED>`. None of these strings contain any forbidden pattern, so audit never false-positives on them.

### 13.2 `ScrubContext` construction (built fresh at export start)

Collect literals & regex rules in strict application order (literal longest-first so paths replaced before bare usernames inside them):

**Step A — path literals & regexes (applied first):**
1. For each literal `p` in `[str(run_dir.resolve()), str(PROJECT_ROOT.resolve()), str(Path.home()), os.path.expanduser("~")]`: replace `p` and `p.replace("\\", "/")` (if non-empty and len > 3) — specifically run_dir variants first (`<RUN>`), then project root (`<PROJECT>`), then home (`<HOME>`). Build ordered list `[(run_dir_str, "<RUN>"), (run_dir_posix, "<RUN>"), (project_root, "<PROJECT>"), (project_root_posix, "<PROJECT>"), (home, "<HOME>"), (home_posix, "<HOME>")]` and apply in that exact sequence via `text.replace(old, new)` (case-insensitive replacement via regex `re.escape(old)` with `flags=re.IGNORECASE` for Windows case-insensitivity — careful `<RUN>` placeholders don't contain `old` so non-overlapping single pass per rule is fine).
2. Regex Windows & Git-Bash user-profile paths (both slash directions, UNC, JSON-escaped):
   - `r"[A-Za-z]:[\\/]+(?:Users|Documents and Settings)[\\/]+[^\\/:*?\"<>|\r\n]+"` (stop at next path separator or quote/newline) → `<HOME>`
   - `r"/[A-Za-z]/Users/[^/\s\"'<>|]+"` (Git-Bash `/c/Users/<user>`) → `<HOME>`
   - `r"\\\\[^\\/\s]+[\\/](?:Users|Documents and Settings)[\\/]+[^\\/\s]+"` → `<HOME>`
   - `r"[A-Za-z]:[\\/]+[^\s\"'<>|]*AppData[\\/]+Local[\\/]+Temp[\\/][^\s\"'<>|]*"` → `<TMP>`
   - `r"[A-Za-z]:[\\/]+[^\s\"'<>|]*AppData[^\s\"'<>|]*"` → `<CACHE_DIR>` (never use `<APPDATA>` as placeholder because the audit forbids `appdata` case-insensitively).

**Step B — identity literals & patterns:**
3. Username `u = getpass.getuser()` plus env `USERNAME` if set and different: if `len(u) >= 3` and `u.lower() not in {"user", "admin", "administrator", "defaultuser", "public", "default"}` → regex `r"(?i)(?<![A-Za-z0-9_])" + re.escape(u) + r"(?![A-Za-z0-9_])"` → `<LOCAL_USER>`. In `audit_bundle`, include `u.lower()` in `audit_literals` whenever `len(u) >= 4` and not a common word.
4. Hostname `h = socket.gethostname()`: if `len(h) >= 4` → case-insensitive word-boundary replace → `<HOST>` (audit checks `h.lower()` substring in lowercase text if `len(h) >= 5` and `h.lower() != "localhost"`).
5. Git identity: run `git config --get user.name` and `git config --get user.email` via subprocess (timeout 3s, `capture_output=True` — read-only) → values non-empty: literal case-insensitive replace `user.name` (if len ≥ 4) → `<AUTHOR>`, `user.email` → `<EMAIL>`. Also env `GIT_AUTHOR_NAME`, `GIT_AUTHOR_EMAIL`, `GIT_COMMITTER_NAME`, `GIT_COMMITTER_EMAIL` if set → same.
6. Generic email regex `r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"` → `<EMAIL>`.

**Step C — secrets (literal env + `.env`/`Settings` secrets + token regexes):**
7. Collect secret literals from **BOTH** `os.environ.items()` **AND** loaded `Settings` / `.env` key-values (critical because `pydantic-settings` reads `.env` without exporting to `os.environ`!): for every `(k, v)` where any token in `("KEY", "SECRET", "TOKEN", "PASSWORD", "CREDENTIAL", "AUTH")` is in `k.upper()` and `len(v.strip()) >= 8` → collect `v` (exact string) → literal replace all occurrences with `<REDACTED>`. **Never** iterate into scrubbing short strings (`len < 8`) so common words like `true` never corrupt text.
8. Token regexes:
   - `r"sk-or-[A-Za-z0-9_-]{10,}"` → `<REDACTED>`
   - `r"sk-ant-[A-Za-z0-9_-]{10,}"` → `<REDACTED>`
   - `r"sk-[A-Za-z0-9]{16,}"` → `<REDACTED>`
   - `r"(?:ghp_|gho_|ghs_|github_pat_)[A-Za-z0-9_]{16,}"` → `<REDACTED>`
   - `r"xox[baprs]-[A-Za-z0-9-]{10,}"` → `<REDACTED>`
   - `r"(?i)Bearer\s+[A-Za-z0-9._~+/=\-]{10,}"` → `"Bearer <REDACTED>"`
   - `r"-----BEGIN [A-Z ]*PRIVATE KEY-----"` → `<REDACTED_PRIVATE_KEY>` (audit checks `PRIVATE KEY-----`)

**Audit (`audit_bundle(out_dir, ctx) -> None`) — fails closed:**
Forbidden audit patterns (checked case-insensitively where noted) against decoded UTF-8 content of **every file** in temporary bundle dir AND relative filenames:
- `ctx.forbidden_substrings_lower`: `run_dir.resolve()` lowercase & posix, `PROJECT_ROOT.resolve()` lowercase & posix, `home` lowercase & posix, username lowercase (if distinctive len ≥ 4), hostname lowercase (if len ≥ 5), git name lowercase (if len ≥ 4), git email lowercase, `appdata`, `c:\users`, `c:\\users`, `c:/users`, `/c/users/`, `documents and settings`, and all collected env/`.env` secret values (exact case-sensitive check + lower check for values with len ≥ 12 — check exact `v in text` always so case-sensitive secrets never slip!).
- `ctx.forbidden_regexes`: `sk-or-[A-Za-z0-9_-]{10,}`, `sk-ant-...`, `sk-[A-Za-z0-9]{16,}`, `ghp_...`, `Bearer\s+[A-Za-z0-9._-]{20,}`, `BEGIN [A-Z ]*PRIVATE KEY`.
On any hit: delete temporary export directory (`shutil.rmtree(tmp_dir, ignore_errors=True)`), raise `ScrubAuditError(f"Audit failed rule={rule_name} file={rel_path}")` — **never include matched text or surrounding context in the exception message or logs!** Exit code 1 in CLI.

### 13.3 Export transaction & bundle file set

CLI: `python -m backend.cli export <run_id> --slug <slug> --title "<short title>" --featured` (or `python -m backend.cli export --verify-all` re-audits every bundle already in `frontend/public/replays/`).

Steps (atomic, never touches `runs/<run_id>` raw data):
0. **Validate `--slug`:** require `re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", slug)` and assert `(replays_dir / slug).resolve().is_relative_to(replays_dir.resolve())` before any directory creation, move, or deletion (including `--remove`/`--prune`).
1. **Verify raw run integrity:** read `runs/<run_id>/events.jsonl` raw bytes; locate last non-empty line (`run_completed`); compute `sha256(data[:offset_of_run_completed_line])`; assert equals `run_completed.data.events_sha256` (for non-completed/crashed runs allow `--allow-incomplete` flag with loud warning, default refuse export of non-terminal runs so public replays always have clean endings). Refuse if `manifest.pack_id` unknown.
2. Create temp dir `frontend/public/replays/.tmp-<slug>-<rand>/` (inside same filesystem volume so final rename atomic).
3. Build in-memory payloads via shared builders:
   - `overview = build_overview_inspector(run_dir)` → `scrub_value(overview, ctx)` → `truncate_inspector_strings(overview)`.
   - `tasks_json[task_id] = scrub_value(build_task_inspector(run_dir, task_id), ctx)` → `truncate_inspector_strings` for all 18 `task_id`s.
   - `events_lines = [json.dumps(scrub_value(ev, ctx), ensure_ascii=False, separators=(",", ":")) for ev in raw_events]` → join with `"\n"` + trailing `"\n"` → encode UTF-8 `events_bytes`; compute `exported_events_sha256 = hashlib.sha256(events_bytes).hexdigest()`.
   - `manifest = scrub_value(json.load(manifest.json), ctx)`; set `manifest["provenance"] = { "events_sha256_raw_prefix": raw_hash, "exported_events_sha256": exported_events_sha256, "exporter_version": "1.0.0", "scrubbed_for_public": True, "scrub_stats": ctx.stats }`.
   - Set `overview["provenance"]["exported_events_sha256"] = exported_events_sha256`, `overview["provenance"]["scrubbed_for_public"] = True`, `overview["provenance"]["scrub_stats"] = ctx.stats` (do provenance assignment BEFORE serializing overview — note above ordering: compute `events_bytes` first so hash exists before serializing `overview` — follow this exact order in code: events → manifest/overview provenance → serialize overview/tasks/manifest).
4. Write into `tmp_dir`:
   - `manifest.json`
   - `events.jsonl`
   - `overview.json`
   - `tasks/<task_id>.json` (18 files)
5. Run `audit_bundle(tmp_dir, ctx)` (scans all 21 files). Then perform a Windows-safe two-step directory swap into `frontend/public/replays/<slug>/`: if target exists, `shutil.move(target, bak_dir)`, then `shutil.move(tmp_dir, target)`, then `shutil.rmtree(bak_dir)` on success (restoring `bak_dir -> target` on any error so audit-failed or locked-file exports never destroy the previous good bundle!). `check_public_tree.py` and `export-verify` must also fail if any leftover `.tmp-*` or `.bak` directories exist under `frontend/public/replays/`.
6. Update `index.json` and `bench.json` and `site-config.json` at `frontend/public/replays/`:
   - Compute `index.json` from all subdirectories `<slug>/manifest.json` + `<slug>/overview.json` currently present in `replays/` (scan existing good bundles — so exporting run #2 doesn't drop run #1 from index! Also support `--prune` flag to reset index to only explicitly listed slugs, or `scripts/sync_replays.py` rebuilding catalog from a chosen slug list — specify CLI `export` merges/updates `<slug>` entry in `index.json` preserving existing others, and `export --remove <slug>` removes one; simpler and clean). Order `replays` list by `featured` desc then `recorded_at` desc. Set `featured_slug` to first `--featured` bundle.
   - `index.json` entry schema (feeds `StaticFileSource.listRuns` and gallery cards):
     ```json
     {
       "slug": "hero-k32-flash-retry",
       "run_id": "20261226-143012-a7f2",
       "title": "K3.2 Flash — 5 tasks rescued on retry",
       "featured": true,
       "recorded_at": "2026-12-26T14:30:12.104Z",
       "executor_model": "moonshotai/kimi-k3.2-flash",
       "effort": "low",
       "pack_hash": "9f3c2a1b...",
       "status": "completed",
       "wall_time_ms": 38420,
       "sum_task_durations_ms": 241300,
       "checks_passed": 72, "check_count": 72,
       "tasks_verified": 18, "task_count": 18,
       "retries_used": 9, "retry_success_tasks": 5, "first_pass_tasks": 12,
       "cost_usd": 0.052914, "tokens_total": 71000, "llm_calls": 29,
       "event_count": 512,
       "exported_events_sha256": "..."
     }
     ```
     Top-level `index.json`: `{ "schema_version": 1, "featured_slug": "...", "python_version": "3.10.11", "pack_id": "core-72", "replays": [...] }`. (Add `check_count`, `task_count`, `max_output_tokens` so `listRuns` mapping to `RunListItem` is 1:1.)
   - `bench.json` = `build_bench_summary(run_dirs_of_all_slugs_in_index, pack_hash=featured_pack_hash)` scrubbed (uses each exported `overview.json` / run summaries — implement `build_bench_summary_from_overviews(list_of_overview_dicts)` pure function used by both `build_bench_summary` and static export so scrubbed values produce consistent rounded numbers!).
   - `site-config.json` for `StaticFileSource.getConfig()`:
     `{ "default_executor_model": <featured model>, "models": <merged pricing & label dict from exported manifests' pricing_snapshot & task specs>, "pricing_source": "recorded_snapshot", "pricing_fetched_at": <export ISO>, "packs": [{ "pack_id": "core-72", "version": ..., "title": "Core 72", "task_count": 18, "check_count": 72, "tasks": [{task_id,title,tag,difficulty,test_names} from tasks/*.json + pack metadata] }], "defaults": { ...from featured manifest.config } }` — enough for `ModelPanel` & `PricePanel` dropdown/price bars to show real model prices even on public static site! (Include `pricing_snapshot` for every model appearing in exported runs so switching replays updates `PricePanel` accurately!)
7. Audit `index.json`, `bench.json`, `site-config.json` too before replacing them.
8. Print size report per file & total MB uncompressed (assert total bundle ≤ `MAX_BUNDLE_BYTES = 4 * 1024 * 1024` (4 MiB) default; if exceeded raise error so operator fixes caps before deploy — typical bundle ~0.8–2.0 MiB).

### 13.4 String truncation caps (applied after scrub, before serialize)

- `code`: never truncated in inspector if guard allowed it (already ≤32 KB by guard — keep full code always so viewer can read/copy exact program!). If `code` came from a run recorded before cap (not possible) assert ≤32 KB.
- `prompt` and `system_prompt` per attempt: max `24_000` chars each → `truncate_ends(s, 24000, head_chars=6000, tail_chars=18000)` for `prompt` (spec at top matters, end has code/failures — keep balanced `head 10_000 + tail 14_000`), inserting exact marker `\n\n… [TRUNCATED {omitted} CHARS FOR EXPORT] …\n\n`. `system_prompt` is ~1 KB so never truncates in practice.
- `pytest_output` and `review.output`: max `24_000` chars each → keep **head 6,000 + tail 18,000** (traceback & summary at tail are most valuable; failure list also in structured `checks` array untruncated except `message` ≤500 chars).
- `spec_prompt`: full (≤8 KB curated).
- `message` fields in `checks`: max 500 chars (with `…` suffix if cut — note marker short `…`).

---

## 14. Security Middleware, Launcher & Static Hosting

### 14.1 Host / Origin / Content-Type guards (anti-CSRF & anti-DNS-rebinding)

Implement `LocalOnlyGuardMiddleware` as a pure ASGI middleware in `backend/server.py` (wraps inside/outside `TrustedHostMiddleware` — use both):
1. `TrustedHostMiddleware(app, allowed_hosts=["127.0.0.1", "localhost", "testserver"])` — rejects requests with `Host: attacker.com` resolving to `127.0.0.1` (DNS rebinding) with 400.
2. `LocalOnlyGuardMiddleware` (checks `scope["type"]`):
   - Allowed origins built from settings: `http://localhost:{port}`, `http://127.0.0.1:{port}` always; if `settings.env == "development"` also `http://localhost:5173`, `http://127.0.0.1:5173`.
   - For WebSocket scope: if `origin` header present and not in `allowed_origins` → send `websocket.close` with code `4403` and return (before accept). Missing `Origin` allowed (non-browser CLI tools).
   - For HTTP scope with method in `{"POST", "PUT", "PATCH", "DELETE"}`:
     - if `origin` header present and not in `allowed_origins` → 403 JSON `{ "detail": "forbidden_origin" }`.
     - if path starts with `/api/` and body expected (`POST`): check `content-type` header starts with `application/json` (if content-length > 0 or method POST — allow empty `{}`? Require `application/json` on all POST `/api/*` and frontend always sends `headers: {"Content-Type": "application/json"}, body: JSON.stringify(...)` even for empty `{}` — consistent & strict; return `415` otherwise).
   - **Security headers (mandatory on all HTTP responses):** attach `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' ws://localhost:* ws://127.0.0.1:*; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: no-referrer`. In the frontend, `pythonHighlight.ts` and Inspector components must render strictly as React elements/text nodes — **never `dangerouslySetInnerHTML`**.
   - Pass through to downstream app for all `GET`/`HEAD` (read-only endpoints are safe cross-origin to read? Cross-origin websites can't read responses without CORS headers anyway, and GET endpoints have zero side effects — ensure no `GET` endpoint triggers runs or side effects! Provider check uses `POST` for side-effect probe; `GET /api/providers/status` only returns cached status or triggers harmless read-only `/models` GET if stale — read-only upstream GET is harmless, keep cache warm so GET doesn't even do network calls by default: `GET /api/providers/status` returns cached status (probing in background on startup once and after runs) and only `POST /api/providers/check` forces synchronous refresh. Even cleaner!).

### 14.2 Launchers & root scripts

Root `package.json` (no dependencies — pure npm script runner via Node built-ins):
```json
{
  "name": "exitzero",
  "private": true,
  "version": "1.0.0",
  "scripts": {
    "start": "node scripts/start.mjs",
    "dev": "node scripts/dev.mjs",
    "build": "npm --prefix frontend run build",
    "build:static": "npm --prefix frontend run build:static",
    "test": "npm --prefix frontend run test",
    "stop": "node scripts/stop.mjs"
  }
}
```
`scripts/start.mjs` (ESM `.mjs` — Node 24 supports top-level `await` and ESM natively; no `"type": "module"` needed in root `package.json` because `.mjs` extension is unambiguous):
1. Parse flags: `--no-open`, `--rebuild`, `--port <n>` (default `process.env.PORT || 8741`; **strictly parse as base-10 integer `1024..65535`** and exit 1 if invalid so `url` is guaranteed strictly `http://localhost:${port}` with zero shell metacharacters), `--help`.
2. Resolve project root from `import.meta.url` (`fileURLToPath`), `process.chdir(root)` so script works when invoked from any cwd.
3. Resolve Python executable: `.venv/Scripts/python.exe` if exists (and `--no-venv` not passed) else `"python"` on PATH (validate by running `python -c "import fastapi, uvicorn"` — if fails print clear instructions `python -m pip install -r requirements.txt` and exit 1).
4. Frontend build check: if `--rebuild` or `frontend/dist/index.html` missing or `maxMtime(frontend/src)` > `mtime(frontend/dist/index.html)` → run `npm --prefix frontend run build` (`spawnSync` stdio inherit, exit on non-zero). Note `runs/` and `.env` never touched.
5. Port check: `fetch('http://127.0.0.1:' + port + '/api/health')` (Node 24 global fetch, short AbortSignal.timeout(800)):
   - If responds 200 and `json.app === "exitzero"`: server already running — skip spawning backend, go straight to opening chromeless window (print `ExitZero already running on port ...`).
   - If port in use by non-ExitZero (or ECONNREFUSED? distinguish via `net.createConnection` port probe): if port occupied by other service → print clear error `Port 8741 is in use by another process. Use --port 8742 or stop it.` and exit 1.
6. Spawn backend:
   `spawn(pythonExe, ['-m', 'uvicorn', 'backend.server:app', '--host', '127.0.0.1', '--port', String(port), '--no-access-log'], { cwd: root, env: { ...process.env, PYTHONUNBUFFERED: '1' }, stdio: ['ignore', 'pipe', 'pipe'] })` (pass `env` to uvicorn backend so backend reads `.env` keys via pydantic-settings — normal; only **sandboxed pytest** strips keys!). Pipe backend stdout/stderr lines to console with `[api]` prefix and redact any `Authorization`, `Bearer ...`, `sk-or-...`, or `sk-...` tokens before printing (we never log headers anyway). Also write PID file `runs/.exitzero.pid` containing JSON `{ pid, port, started_at: new Date().toISOString() }` (create `runs/` dir).
7. Poll `http://127.0.0.1:${port}/api/health` every 250 ms up to 30 s until `{ ok: true, app: "exitzero" }`. If backend child exits early → print last 30 stderr lines and exit non-zero (never open browser to dead port).
8. Open chromeless window (`openAppWindow(url)`):
   Candidate list on win32:
   - Edge paths: `${process.env['ProgramFiles(x86)']}\\Microsoft\\Edge\\Application\\msedge.exe`, `${process.env.ProgramFiles}\\Microsoft\\Edge\\Application\\msedge.exe` (also check `fs.existsSync`).
     Try `spawn(edgePath, ['--app=' + url, '--window-size=1600,900', '--window-position=60,30'], { detached: true, stdio: 'ignore' })` → `.unref()` (detached so closing launcher terminal or browser window lifecycle is independent; note backend stays running in launcher console — print message: `"ExitZero window opened. Keep this console open while running. Press Ctrl+C or run 'npm run stop' to stop the backend."`).
     Verify spawn `error` event not emitted (wait 800ms or attach once `error` listener before falling through to Chrome).
   - Chrome paths: `${ProgramFiles}\\Google\\Chrome\\Application\\chrome.exe`, `${ProgramFiles(x86)}\\...` → same args with `--app=`.
   - Fallback default browser: `spawn('cmd', ['/c', 'start', '', url], { detached: true, stdio: 'ignore' }).unref()`.
9. Signal & exit cleanup: `process.on('SIGINT')` / `SIGTERM` → if this launcher spawned backend, kill child tree via `spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'])` (kills uvicorn + any lingering pytest process trees on Windows; our backend also has graceful lifespan cancel that terminates Job Objects on SIGINT, and Job `KILL_ON_JOB_CLOSE` closes handles when backend process dies — double protection!). Delete PID file if owned.
10. `start.bat` (CRLF line endings — write with `\r\n`! PowerShell execution policy can block `.ps1` double-click otherwise; `.bat` double-click always works):
    ```bat
    @echo off
    cd /d "%~dp0"
    title ExitZero Backend (localhost:8741)
    node scripts/start.mjs %*
    if errorlevel 1 pause
    ```
11. `start.ps1`: `Set-Location $PSScriptRoot; node scripts/start.mjs @args; if ($LASTEXITCODE -ne 0) { Read-Host 'Press Enter to close' }` — instruct users if double-clicking `.ps1` is blocked use `start.bat` or `npm start` (README leads with `start.bat` / `npm start`).
12. `scripts/dev.mjs`: spawns uvicorn (`--reload --host 127.0.0.1 --port 8741`) AND `npm --prefix frontend run dev` concurrently, prefixes logs `[api]` / `[web]`, sets `ENV=development` for backend (so `OriginGuard` allows 5173), opens `http://localhost:5173` in default browser unless `--no-open`, cleans both child trees on exit.
13. `scripts/stop.mjs`: reads `runs/.exitzero.pid` if present → **strictly validate `pid` as a positive base-10 integer** (abort if non-integer — prevents PowerShell command injection!) → verifies process command line via PowerShell CIM (`Get-CimInstance Win32_Process -Filter "ProcessId=${intPid}"`) requiring `CommandLine` to contain `backend.server:app` (never broad `uvicorn` or `start.mjs` — avoids killing unrelated processes on your host!) → `taskkill /PID ${intPid} /T /F` → fallback `Get-NetTCPConnection -LocalPort ${intPort} -State Listen` owner PID verified `CommandLine` contains `backend.server:app`.

### 14.3 Static hosting configuration (committed in repo)

`frontend/public/_redirects`:
```
/*    /index.html   200
```
`frontend/public/_headers` (Cloudflare Pages):
```
/*
  Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: no-referrer
/assets/*
  Cache-Control: public, max-age=31536000, immutable
/replays/index.json
  Cache-Control: public, max-age=0, must-revalidate
/replays/*
  Cache-Control: public, max-age=300
/index.html
  Cache-Control: public, max-age=0, must-revalidate
```
`vercel.json` at repo root (optional fallback — uses `frontend` root directory settings in Vercel dashboard or CLI):
```json
{
  "version": 2,
  "buildCommand": "npm run build:static",
  "outputDirectory": "dist-static",
  "rewrites": [{ "source": "/((?!replays/|assets/).*)", "destination": "/index.html" }]
}
```
(When Vercel project root directory is set to `frontend`, `vercel.json` inside `frontend/vercel.json` with `buildCommand: "npm run build:static"`, `outputDirectory: "dist-static"` and same rewrites — put `vercel.json` in `frontend/` so paths match `cd frontend && npm run build:static`. Specify `frontend/vercel.json` — cleaner!)

Cloudflare Pages Git integration settings (documented in README & `P5-T2`):
- Root directory: `/` (repo root) or `frontend` — if root = `/`: build command `cd frontend && npm ci && npm run build:static`, output directory `frontend/dist-static`. Set env `NODE_VERSION = 24`.
- All curated replay bundles live in `frontend/public/replays/` → Vite automatically copies `public/` verbatim into `dist-static/` on `build:static` — zero extra copy step or symlinks needed on Windows!

---

## 15. Deterministic Testing & Parity Strategy

### 15.1 Cross-language reducer golden test (Python ↔ TypeScript)

- Canonical generator: `scripts/make_golden_fixture.py` builds a synthetic run event list in memory via `backend/events.py` validators & `RunRecorder`-style envelope wrapping (deterministic fixed `seq = 1..N`, fixed `t_ms` values, fixed `ts` strings derived from base timestamp + `t_ms`) covering:
  - `run_started` (3 tasks × 4 tests = 12 checks mini-pack? Use full 18 tasks × 4 = 72 metadata entries from real `pack.json` so reducer shape matches production! Yes — load real `pack.json` specs metadata for `run_started.tasks` with fixed synthetic durations).
  - `stage_changed` `spawn` → `plan_created` → 10× `worker_spawned` → `task_assigned` batch → `stage_changed` `run`.
  - Rich scenario on first 3 tasks: `exec-01` R1 fails 2 tests (`check_started`, 2 `check_passed` + 2 `check_failed` with synthetic path-containing `message` strings like `File "C:\\Users\\alice\\Music\\ExitZero\\runs\\...\\solution.py"` — **never commit real host usernames** — `pytest_finished` exit 1, `attempt_finished`, `retry_scheduled`, R2 repair succeeds 4/4 → `task_finished(verified=true)`); `exec-02` passes R1 4/4; `exec-03` fails guard (`code_generated` with `ast_guard_passed=false`, `check_failed` reason `guard_rejected` ×4, `attempt_finished`) then R2 fails timeout (`check_started`, `check_failed` reason `timeout` ×4, `pytest_finished` timed_out true) then R3 `llm_error` (`llm_call_finished` `ok=false`); `llm_throttled` + `cost_updated` events after every `llm_call_finished` + `worker_progress` events + `llm_call_started` events so `active_calls` and `lane_segments` and `log` and `ticker` all exercised.
  - `stage_changed` `review` → `review_started` → `review_task_result` for passing tasks (one `clean_room_ok=true`, include one `clean_room_ok=false` scenario? If a task verified in attempt then fails clean-room, hexes flip red — include that case in fixture so regression logic is parity-tested! Make `exec-02`'s task pass R1 then fail 1 test in clean-room review with `suite="review"` `check_failed` + `review_task_result(clean_room_ok=false)` → final `checks_passed` = 67, `tasks_verified` = 1 (only `exec-01` task survived clean-room)! Powerful edge-case fixture.) → `review_completed` → `stage_changed` `done` → `run_completed`.
  - Fold with `backend/state.py` `fold_events(events, clock_ms)` → `expected` dict (pure JSON-serializable: only dict/list/str/int/float/bool/None — floats normalized via `r8()` helper and `-0.0` → `0.0`, dict keys order irrelevant because both tests do deep structural equality).
  - Write `tests/fixtures/reducer_golden.json` = `{ "events": [...], "expected": expected }`.
- Python test `tests/test_state.py`: `assert fold_events(golden["events"]) == golden["expected"]` (round-trip JSON compare).
- Vitest `frontend/src/state/__tests__/reducer.test.ts`: imports `../../../tests/fixtures/reducer_golden.json` (enable `"resolveJsonModule": true` in `tsconfig.json` and Vitest handles JSON import natively) and `expect(foldEvents(golden.events as RunEnvelope[])).toEqual(golden.expected)`. **One fixture proves Python recorder/summary truth and TypeScript HUD truth are identical down to every log string and segment interval.**

### 15.2 Replay determinism property tests (Vitest)

In `frontend/src/replay/__tests__/replay.test.ts`:
- For `t` in `0 .. durationMs` step `Math.floor(durationMs / 20)`: `stateAt = buildStateAt(events, t)` deep-equals `fold(events.filter(e => e.t_ms <= t))` (and `clockMs` set separately to `t`). Scrubbing backward, jumping to `FIT 45s` midpoint, `seek(nextRetry)` all produce identical `RunState` to sequential playback.
- Fake timers (`vi.useFakeTimers` + mock `performance.now`) test `ReplayEngine.play` → advance 1000ms at `1×` vs `2×` vs `fit` → exact `clockMs` advanced, and pause stops advancement, and `FIT 45s` reaches `durationMs` in 45,000ms wall time (±1 frame clamp).

### 15.3 Sandbox & security tests (`tests/test_sandbox.py`, `tests/test_guard.py`, `tests/test_api_rest.py`)

Concrete mandatory tests with commands:
- Infinite CPU spin `while True: pass` in `solution.py` → `run_pytest_sandbox` returns `timed_out=True` within `timeout_s + 2.0s` wall time (use test override `timeout_s=2.0` to keep suite fast), all 4 checks `timeout`, and **`psutil` check: zero surviving child/grandchild processes of current process with cwd under attempt dir (snapshot `psutil.Process().children(recursive=True)` before & after — no leaked python processes)**.
- Memory bomb test (allocate large list in loop) with Job `ProcessMemoryLimit` → terminates fast (`MemoryError` in test output or killed) without crashing host backend, all checks resolved non-green.
- Subprocess spawn attempt in code `import subprocess` → AST guard rejects before pytest (`ast_guard_passed=False`, zero subprocess spawned). Code with `open("C:/Windows/win.ini").read()` → guard rejects. Code with `__import__('os')` → guard rejects.
- Canary secret test: set env `EXITZERO_TEST_CANARY_SECRET="sk-or-canary1234567890abcdef"` in parent process env → run pytest code that prints `os.environ.get("EXITZERO_TEST_CANARY_SECRET")` — AST guard bans `os` import anyway; also run benign test module that prints `os.environ` via test-side conftest? Simpler test of env dict directly: assert `'EXITZERO_TEST_CANARY_SECRET' not in build_clean_env(...)`, plus run `python -c "import os; print(sorted(os.environ.keys()))"` with clean env asserting no `*_KEY`/`*_TOKEN` keys present.
- Pristine test restoration test: model code attempts to read or tamper? `open` banned; also runner copies tests fresh from repo each attempt — test that modifying a leftover `test_solution.py` in sandbox before next attempt still runs original repo tests (runner overwrites directory cleanly).
- API anti-CSRF/SSRF tests (`TestClient`):
  - `POST /api/runs` with `Origin: https://evil.example` → `403`.
  - `POST /api/runs` with `Host: evil.example` → `400` (TrustedHostMiddleware).
  - `POST /api/runs` with body containing `"base_url": "http://169.254.169.254"` or `"lane_count": 50` → `422` (`extra="forbid"` / unknown field) — proves SSRF/LAN spawn params rejected.
  - `POST /api/runs` with unknown `model` `"../../evil"` or unconfigured model → `422`/`400`.
  - Double `POST /api/runs` concurrently while mock run active → one `202`, second `409`.
  - WS connect with header `Origin: https://evil.example` → rejected before accept (`4403`).

### 15.4 Scrub, export & static parity tests (`tests/test_scrub_export.py`)

- Build synthetic run dir with planted **synthetic** canaries (monkeypatching `getpass.getuser` → `"alice"`, `socket.gethostname` → `"WORKSTATION-01"`, git identity → `"Example Author"` / `"alice@example.invalid"`, and fake `.env`/`os.environ` secret built via string concatenation `"sk-or-" + "test1234567890abcdef"`) in `events.jsonl` messages, `code.py` comments, `prompt.txt`, `pytest_output.txt`, `meta.json` (`C:\Users\alice\...`, `/c/Users/alice`, `alice`, `WORKSTATION-01`, `Example Author`, `alice@example.invalid`, fake key, `Bearer abcdefghijklmnop`). Run exporter → `audit_bundle` passes; `grep`-style search over every exported byte finds zero canaries; placeholders `<RUN>`/`<HOME>`/`<REDACTED>` present where expected. Also test that a secret present ONLY in `.env` (not `os.environ`) is scrubbed and audited!
- **Offline test isolation (`tests/conftest.py`):** add an autouse pytest fixture that blocks real outbound `httpx` network calls unless `--live` is explicitly passed, so automated test suites can never accidentally burn paid API credits.
- Negative audit test: monkeypatch `scrub_text` to be identity (no-op) → exporter aborts with `ScrubAuditError`, CLI exit code non-zero, target public directory untouched and temp dir removed. Proves fail-closed path works.
- Raw hash tamper test: modify one byte in local `events.jsonl` before `run_completed` line after run end → exporter refuses with hash mismatch error. Proves tamper-evidence works.
- **Live-vs-static parity test:** spin FastAPI `TestClient` on a completed run dir → fetch `/api/runs/{id}/inspector/overview` and `/inspector/tasks/{task_id}` for all 18 tasks → compute `scrub_value` + `truncate_inspector_strings` with same context → assert exact equality (`==`) with `json.loads` of exported `overview.json` and `tasks/<task_id>.json` (with `provenance.scrubbed_for_public` difference handled by comparing after aligning those two flags or testing scrubbed live body with `exported_events_sha256` injected — specify parity helper `normalize_for_parity(obj)` sets `provenance.scrubbed_for_public` and `exported_events_sha256` equal on both before asserting `==` — explicit and honest). Also fold raw events vs exported events and assert `checks[i].status`, `cost`, `tasks` `verified` flags identical.
- Size test: run with long pytest output (`print("x"*100_000)` inside test module — our tests fixture can have a test that prints 100KB then passes — runner captures output, inspector truncates to ≤24,000 chars with `TRUNCATED` marker, bundle stays <4 MiB).

### 15.5 End-to-end smoke checks without Playwright

Node 24 has built-in `fetch` and `WebSocket` → write `scripts/e2e_check.mjs` (used in `P4-T6` and `P5-T2`) taking a base URL:
- For local live base URL (`http://127.0.0.1:8741`): checks `/` returns HTML containing root div, `/assets/...` 200, `/api/health` `app==="exitzero"`, WS connect to latest run `?after_seq=0` receives `hello` + contiguous envelopes `1..N` ending with `control: "end"` close `4000`, inspector endpoints return 200 & 4 checks per task.
- For static public base URL (both `python -m http.server` on `dist-static` and live `https://*.pages.dev`): checks `/` HTML, `replays/index.json`, `replays/bench.json`, `replays/site-config.json`, featured `manifest.json` + `events.jsonl` (parse all lines, assert `seq` contiguous `1..N` and final `run_completed`) and all 18 `tasks/<task_id>.json` return HTTP 200 with expected `task_id` and 4 `test_names` — **verifies public bundle completeness without browser automation**! Also run inside browser DevTools console one-liner documented in `DEMO.md` for visual WS=0 check.