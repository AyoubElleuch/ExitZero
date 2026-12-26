# ExitZero

> **Exit code 0, or it didn't happen.**
> *ONE ORCHESTRATOR · TEN LANES · PROVEN BY PYTEST*

ExitZero is a real-time 10-lane parallel LLM code verification HUD and zero-backend replay engine. Every glowing wire, status dot, hexagon, log line, and dollar on screen is driven by real OpenRouter API calls and real local `pytest` subprocess execution—never simulated timers or hardcoded numbers.

## How It Works

1. **18 Curated Stdlib Specs × 4 Unit Tests = 72 Checks (`core-72`)**: Pure-Python systems & parsing tasks (`token_bucket`, `sliding_window`, `ttl_kv`, `lru_ttl`, `csv_nested`, `cron_next`, `expr_eval`, `topo_sort`, `intervals`, `retry_policy`, `json_patch`, `semver`, `fsm`, `md_table`, `mvcc_kv`, `bloom`, `haversine`, `config_merge`).
2. **Bounded 10-Lane Swarm**: An LPT local scheduler dispatches tasks across 10 worker lanes with AIMD concurrency control, explicit `reasoning_effort`, output token caps, and up to 2 automatic repairs fed with real `pytest` tracebacks.
3. **Isolated Local Sandbox (Cross-OS)**:
   - Single-file `solution.py` output only (no LLM shell access).
   - AST static import/call/attribute guard before execution.
   - Secret-free subprocess environment (`OPENROUTER_API_KEY` is never exposed to child processes).
   - Atomic process-tree termination & memory limits (Windows Job Objects on Windows; POSIX process groups + `SIGKILL` on macOS/Linux).
4. **Clean-Room Review Stage**: Passing solutions are re-verified in fresh directories against pristine test files before turning `done`.
5. **WAL Recording & Zero-Backend Static Replay**: Every run writes append-only `events.jsonl` with a SHA-256 prefix hash. The exact same React/TypeScript HUD plays live runs over WebSockets and replays scrubbed static bundles with zero backend.

## Quickstart (Windows, macOS & Linux)

**Prerequisites:** Python 3.10+ and Node.js 18+.

```bash
# 1. Install Python & frontend dependencies
pip install -r requirements.txt
npm --prefix frontend install

# 2. Configure your OpenRouter API key
cp .env.example .env
# Edit .env and set OPENROUTER_API_KEY=sk-or-...

# 3. Verify the 72-test pack locally ($0 LLM spend)
python -m backend.cli verify-pack core-72

# 4. Launch the chromeless HUD on http://127.0.0.1:8741
npm start
```

On Windows you can also double-click `start.bat` (or run `.\start.ps1`). Stop the server anytime with `npm run stop` (or `stop.bat`).

## CLI Commands

```bash
# Run a live 10-lane swarm headlessly
python -m backend.cli run --pack core-72 --effort low --lanes 10 --budget 1.0

# List recorded runs
python -m backend.cli list

# Export a scrubbed, audited static replay bundle for public hosting
python -m backend.cli export <run_id> --slug my-replay --title "My Replay" --featured

# Build zero-backend static site (output: frontend/dist-static/)
npm run build:static
```

## Security Model (Honest Scope)

ExitZero is designed as a **local single-user tool** bound strictly to `127.0.0.1:8741` with Host/Origin/CSP guards. Its AST guard, secret-free environment, and Windows Job Objects / POSIX process groups defend against accidental scope overreach, runaway loops, and test tampering—it is not a multi-tenant cloud sandbox, which is why public deployments run strictly in zero-backend `static-replay` mode.

## License

MIT — see [LICENSE](./LICENSE).
