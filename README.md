<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="frontend/public/logos/exitzero-light.svg" />
  <source media="(prefers-color-scheme: light)" srcset="frontend/public/logos/exitzero-dark.svg" />
  <img alt="ExitZero" src="frontend/public/logos/exitzero-dark.svg" width="280" />
</picture>

<br />
<br />

**Exit code 0, or it didn't happen.**

<p>
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Node.js-18+-339933?style=flat-square&logo=nodedotjs&logoColor=white" alt="Node.js 18+" />
  <img src="https://img.shields.io/badge/Lanes-10_Parallel-2E7CF6?style=flat-square" alt="10 Parallel Lanes" />
  <img src="https://img.shields.io/badge/Checks-72_Pytest-26D07C?style=flat-square&logo=pytest&logoColor=white" alt="72 Pytest Checks" />
  <img src="https://img.shields.io/badge/Packs-Default_%7C_Hard_%7C_Extra_Hard-F5A623?style=flat-square" alt="Difficulty Packs" />
  <img src="https://img.shields.io/badge/License-MIT-gray?style=flat-square" alt="MIT License" />
</p>

</div>

---

## What is ExitZero?

ExitZero is a local benchmark runner and live HUD for coding LLMs. Pick a model, pick a difficulty pack, and hit run: a local scheduler spreads 18 Python programming tasks (4 unit tests each, 72 checks total) across 10 parallel worker lanes. Every solution gets executed locally under `pytest`. If a test fails, ExitZero feeds the real traceback back to that lane for up to two repair attempts. Anything that passes gets re-run in a clean directory against untouched test files.

Nothing on the screen is faked. Every hex cell, retry counter, token count, and dollar figure comes from live API responses and real `pytest` processes on your machine.

---

## Anatomy of the HUD

Here is a run caught mid-flight (20.9 seconds into a 46.4-second `core-72` run on `deepseek-v4.1-flash`):

![ExitZero HUD Annotated Walkthrough](docs/media/hud-annotated.png)

1. **Timeline (top-left):** A 10-row dot matrix, one row per worker lane (`exec-01` through `exec-10`). Each dot represents a slice of the run's wall clock: **blue** means generating or testing, **amber** means repairing from a `pytest` traceback, **green** means verified, and **red** means out of retries.
2. **Model & Live Pricing (mid-left):** Active model, context window, max output token slider, prompt toggles (`sig`, `trace`), reasoning effort (`low` / `med` / `high` / `max`), and live per-1M-token pricing with prompt cache hit rate.
3. **10 Parallel Agent Lanes (center):** Each lane picks up tasks from the local Longest Processing Time (LPT) queue. Glowing blue and amber wires trace live dispatch and retries (`R1 generate`, `R2 repair`) before verified tasks merge on the right.
4. **72 Pytest Checks (top-right):** Every hex is one unit test (`18 tasks × 4 tests`). Below the grid you get live pass counts, active lane count, speedup versus running single-lane, and first-pass rate.
5. **Live Run Log (bottom-left):** Timestamped stream of every API call, token batch, `pytest` exit code, retry, and clean-room verification event.
6. **Pack Benchmark (bottom-center):** Leaderboard for the selected difficulty pack, with one-click run diffs (`Diff`) and Markdown / CSV export.
7. **Live Cost Meter (bottom-right):** Provider-reported spend against your hard per-run budget cap (`RUN_BUDGET_USD`), with tabs to swap the big readout between `COST`, `CHECKS`, `WALL`, and `TOKENS`.

---

## Screenshots Across States

### 1. Mid-Run Swarm Activity
Five lanes are still crunching (`CRON` and `INTERVALS` on attempt 1; `JSON-PATCH`, `SEMVER`, and `MARKDOWN` repairing from tracebacks on attempt 2) while five lanes have already finished. At 20.9 seconds in, the swarm is running 4.0× faster than a single lane.

![ExitZero Mid-Run](docs/media/hud-running.png)

### 2. Completed Run (`Default` · `core-72`)
All 10 lanes done at 46.4 seconds: 68/72 checks passed (17/18 tasks verified in clean-room review) for **$0.00692** across 25 API calls. The `BENCH · DEFAULT` panel compares it side by side against earlier runs on the same pack.

![ExitZero Default Completed](docs/media/hud-default-done.png)

### 3. Extra Hard Pack (`extreme-72`)
Switch between **Default** (`core-72`), **Hard** (`hard-72`), and **Extra Hard** (`extreme-72`) in the top bar, or load your own custom pack. Below is `kimi-k3.2-flash (high)` clearing 72/72 on Extra Hard in 1m 16s for **$0.0741** after 10 traceback retries.

![ExitZero Extra Hard 72/72](docs/media/hud-extra-hard.png)

### 4. Model Picker (496+ Models)
Click the model selector to search across OpenRouter, OpenAI, Google Gemini, Anthropic, or a local OpenAI-compatible server (Ollama, LM Studio, vLLM). Pin favorites and check context windows and input/output pricing before spending a cent.

![ExitZero Model Picker](docs/media/hud-model-picker.png)

### 5. Code & Pytest Inspector
Click any lane or hex cell to open the inspector drawer. Flip between `CODE`, `DIFF`, `PYTEST`, `PROMPT`, and `REVIEW`, and switch between attempts (`R1 (0/4)` -> `R2 (4/4)`) to see what broke and how the model fixed it.

![ExitZero Code Inspector](docs/media/hud-inspector.png)

---

## Task Packs

ExitZero ships with three 72-check packs (18 pure-Python tasks × 4 unit tests each) plus a `custom` folder for your own tasks:

| Pack | UI Tab | Focus |
|---|---|---|
| `core-72` | **Default** | Standard-library systems & parsing (`token_bucket`, `lru_ttl`, `cron_next`, `json_patch`, `mvcc_kv`, `semver`, `csv_nested`, …) |
| `hard-72` | **Hard** | Algorithms, compilers, and systems problems |
| `extreme-72` | **Extra Hard** | Frontier-level CS & systems (`link_cut_tree`, `fft_bigint`, `datalog_eval`, `tls_asn1_der`, `window_sql`, …) |
| `custom` | **Custom** | Drop in your own task specs and `pytest` suites |

Version 1.1.0 keeps 18 tasks and four scored tests per task in each Python tier.
Default checks boundary conditions, Hard combines operations, and Extra Hard
checks larger inputs and longer sequences of changes. A test passes only when
all its assertions pass. Compare scores within the same pack hash. Older runs
remain available for replay, but the leaderboard starts fresh for each new hash.

Every run is saved to `runs/<run_id>/events.jsonl` so you can scrub through it later in the HUD, compare runs, or export a scrubbed static replay site (`npm run build:static`).

---

## Quick Start

### Requirements

| Tool | Version |
|---|---|
| Python | 3.10+ |
| Node.js | 18+ |
| Browser | Edge or Chrome (launches as a borderless app window); any modern browser works as fallback |
| OS | Windows (primary, tested), macOS, Linux |

### Setup & Launch

```bash
git clone https://github.com/AyoubElleuch/ExitZero
cd ExitZero

# 1. Create a Python venv (npm start picks up .venv automatically)
python -m venv .venv
# Windows:      .venv\Scripts\python -m pip install -r requirements.txt
# macOS/Linux:  .venv/bin/python -m pip install -r requirements.txt

# 2. Add at least one API key (or add keys later in the HUD settings modal)
cp .env.example .env

# 3. Start the backend and open the HUD
npm start
```

`npm start` installs frontend packages and builds `frontend/dist` on first launch, starts FastAPI on `http://127.0.0.1:8741`, and opens a borderless Edge/Chrome window. On Windows you can also double-click `start.bat`.

**Stop:** press `Ctrl+C` in the terminal, or run `npm run stop` (`stop.bat` on Windows).

### Try It Without Spending Money

- **Recorded replays:** the HUD loads your recorded runs out of the box, no API key required.
- **Verify a pack locally:** `python -m backend.cli verify-pack core-72` runs all 72 checks against reference solutions with zero LLM calls.
- **Free or local models:** pick any `:free` model on OpenRouter, or set `CUSTOM_API_BASE_URL` to a local Ollama / LM Studio / vLLM server.

### What Does a Run Cost?

That depends on the model and how many retries it needs. A full 72-check `core-72` run on a fast budget model runs well under a penny (the `deepseek-v4.1-flash` run above cost **$0.00692** for 25 calls). Heavier reasoning models cost more. Every run enforces a hard stop at `RUN_BUDGET_USD` (default `$2.00`).

---

## Configuration

Settings live in `.env` (see [.env.example](.env.example)):

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | – | OpenRouter (hundreds of models with live pricing) |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` | – | Direct OpenAI |
| `GEMINI_API_KEY` | – | Direct Google Gemini |
| `ANTHROPIC_API_KEY` | – | Direct Anthropic |
| `INFRON_API_KEY` | – | Infron inference key for the `infron::` profiles |
| `INFRON_BUDGET_USD` | – | Optional Infron spend limit in the HUD |
| `CUSTOM_API_BASE_URL` / `CUSTOM_API_KEY` | – | Any OpenAI-compatible server (Ollama, LM Studio, vLLM) |
| `EXECUTOR_MODEL` / `ORCHESTRATOR_MODEL` | from `config/models.json` | Default models |
| `RUN_BUDGET_USD` | `2.0` | Hard spend cap per run |
| `PORT` | `8741` | Local HTTP/WebSocket port |

---

## CLI

```bash
python -m backend.cli run --pack core-72 --effort low --lanes 10 --budget 1.0   # headless run
python -m backend.cli list                                                    # list recorded runs
python -m backend.cli export <run_id> --slug my-replay --title "My Replay"    # scrubbed replay bundle
npm run build:static                                                          # static replay site -> frontend/dist-static/
```

---

## Security

ExitZero is a **local, single-user tool**. The backend binds to `127.0.0.1` only and has no authentication, so never expose port `8741` to a network.

Generated Python code runs with:
- an AST guard checking imports and calls before execution
- a secret-free subprocess environment
- per-test timeouts and memory limits (Windows Job Objects / POSIX process groups)

These reduce risk, but they are **not a hardened sandbox**. Read [SECURITY.md](SECURITY.md) before running untrusted models or third-party task packs.

---

## Contributing & License

PRs are welcome. Check [CONTRIBUTING.md](CONTRIBUTING.md) for dev setup and tests, and [ARCHITECTURE.md](ARCHITECTURE.md) for how the scheduler, runner, and HUD fit together.

Licensed under [MIT](LICENSE).

### Running a benchmark through Infron

Set `INFRON_API_KEY` in `.env` or in the API Keys dialog, then select **Infron** in the model picker. For a headless run, use `--model infron::deepseek/deepseek-v4-flash`. ExitZero removes `infron::` before sending the request. Without that prefix a vendor/model ID can select OpenRouter instead.

The three profiles use the [Chat Completions endpoint](https://infron.ai/docs/frameworks-and-integrations/openai-sdk). If a response omits cost, ExitZero estimates spend from token counts using the January 2, 2027 standard rates for [DeepSeek V4 Flash](https://infron.ai/models/deepseek/deepseek-v4-flash), [GPT-4o mini](https://infron.ai/models/openai/gpt-4o-mini) and [GPT-5 mini](https://infron.ai/models/openai/gpt-5-mini). The DeepSeek fallback uses the higher of the two listed rates. Check current prices before a run. Routes and account rates can change.

### Private model roster and stream-rate benchmark

For a private OpenAI-compatible endpoint, optionally set `CUSTOM_MODEL_PROFILES`
to a JSON list of configured model IDs, labels, and optional operator-declared
runtime effort (see `.env.example`). This activates custom-only provider
discovery: only matching IDs currently listed by the endpoint can start a run.
Known IDs absent from discovery remain visible as offline; failed discovery is
shown as unknown rather than assuming availability. No public catalog/key
settings are used in this mode. The upstream endpoint remains the operator's
responsibility (enforce private routing and isolation there). An optional
`CUSTOM_CONCURRENCY_CAP` bounds run concurrency. HTTP, CLI run/CI and engine entry points reject requests above the cap; a sweep validates every requested session count before starting its first run. Counts are not silently reduced.

Benchmark comparisons group completed runs with the same pack hash, requested
effort, lane/slot settings, token cap, budget, retry/time-limit and prompt/review
settings. Missing configuration is not ranked across cohorts. Cancelled and
diagnostic-only records do not become leaderboard scores.
The displayed runtime effort is operator-declared, not proof of actual model
reasoning or an API parameter.

* **Observed stream t/s (approximate)** uses provider-reported output tokens
  divided by the client-observed interval from the first to last non-empty
  generated delta. Separate content and reasoning windows are recorded. It
  excludes role/usage/finish frames and time before the first or after the last
  delta. SSE messages can contain multiple tokens, and buffering or client
  delays can distort timings; this is not exact engine decode throughput.
* **Aggregate stream t/s** sums qualified output tokens and divides by the
  union of their overlapping active-generation windows within one run; coverage
  shows measured/finished executor calls. Single-delta, buffered/very short,
  incomplete, non-streaming, ambiguous reasoning-token accounting or missing/partially unobserved usage is not assigned
  a decode estimate.
* **Recorded run output/s** divides recorded output tokens by total wall time,
  including verification, waiting and retries. Older runs without observed
  windows retain their original quality/effective-run measurements with stream
  rate unavailable.

No historical timing is fabricated. A provider with an actual decode counter is
needed for precise engine-side token timing.
