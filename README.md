# ExitZero

> **Exit code 0, or it didn't happen.**
> *ONE ORCHESTRATOR · TEN LANES · PROVEN BY PYTEST*

ExitZero runs a 10-lane parallel swarm of LLM coders and proves every answer with **real local `pytest` runs**. A live HUD shows each lane, retry, test result, token, and dollar as it happens. Nothing on screen is simulated: the numbers come from real API calls and real test processes.

![ExitZero HUD](docs/media/hud.png)

## Features

- **72 real checks (`core-72`)**: 18 pure-Python tasks (`token_bucket`, `lru_ttl`, `cron_next`, `json_patch`, `mvcc_kv`, …) × 4 unit tests each.
- **10 parallel lanes**: a local scheduler spreads tasks across lanes, with up to 2 automatic repair attempts fed by real pytest tracebacks.
- **Any model**: OpenRouter, OpenAI, Gemini, Anthropic, or a local OpenAI-compatible server (Ollama, LM Studio, vLLM).
- **Clean-room review**: passing solutions are re-tested in a fresh directory against pristine tests.
- **Spend control**: live cost meter plus a hard per-run budget cap (`RUN_BUDGET_USD`, default `$2`).
- **Record & replay**: every run is saved as `events.jsonl` and can be replayed in the same HUD, or exported as a static site.

## Requirements

| | Version |
|---|---|
| Python | 3.10+ |
| Node.js | 18+ |
| Browser | Edge or Chrome (opens as a borderless app window); any browser works as a fallback |
| OS | Windows (primary, tested), macOS, Linux |

## Quick start

```bash
git clone https://github.com/<your-handle>/ExitZero
cd ExitZero

# 1. Python deps (a project venv is recommended - npm start uses it automatically)
python -m venv .venv
# Windows:      .venv\Scripts\python -m pip install -r requirements.txt
# macOS/Linux:  .venv/bin/python -m pip install -r requirements.txt

# 2. API key(s)
cp .env.example .env        # then set at least one key, e.g. OPENROUTER_API_KEY
                            # (you can also add keys later in the HUD settings)

# 3. Launch
npm start
```

`npm start` installs frontend packages and builds the UI on first run, starts the backend on `http://127.0.0.1:8741`, and opens the HUD in a borderless Edge/Chrome window.

On Windows you can also double-click `start.bat`.

**Stop:** press `Ctrl+C` in the terminal, or run `npm run stop` (or `stop.bat`).

### Try it without spending money

- **Replays:** the HUD loads the latest recorded run on start; no key needed.
- **Verify the test pack:** `python -m backend.cli verify-pack core-72` runs all 72 checks against the reference solutions with zero LLM calls.
- **Free/local models:** pick a `:free` OpenRouter model, or point `CUSTOM_API_BASE_URL` at a local Ollama/LM Studio server.

### What does a run cost?

It depends on the model. A full `core-72` run on a cheap model costs well under one cent (one measured run: about \$0.007 for 25 calls and 75k tokens). Frontier models cost more. Every run stops at `RUN_BUDGET_USD`.

## Configuration

All settings live in `.env` (see [.env.example](.env.example)):

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | – | OpenRouter (hundreds of models, live pricing) |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` | – | Direct OpenAI |
| `GEMINI_API_KEY` | – | Direct Google Gemini |
| `ANTHROPIC_API_KEY` | – | Direct Anthropic |
| `CUSTOM_API_BASE_URL` / `CUSTOM_API_KEY` | – | Any OpenAI-compatible server |
| `EXECUTOR_MODEL` / `ORCHESTRATOR_MODEL` | from `config/models.json` | Default models |
| `RUN_BUDGET_USD` | `2.0` | Hard spend cap per run |
| `PORT` | `8741` | Local port |

## CLI

```bash
python -m backend.cli run --pack core-72 --effort low --lanes 10 --budget 1.0   # headless run
python -m backend.cli list                                                    # list recorded runs
python -m backend.cli export <run_id> --slug my-replay --title "My Replay"    # scrubbed replay bundle
npm run build:static                                                          # static replay site -> frontend/dist-static/
```

## Security

ExitZero is a **local, single-user tool**. The backend binds to `127.0.0.1` only and has **no login**: never expose port 8741 to a network.

LLM-generated code runs under several guards:

- an AST guard that checks imports and calls before execution
- a secret-free environment
- timeouts and memory limits (Windows Job Objects / POSIX process groups)

These guards reduce risk, but they are **not a hardened sandbox**. Read [SECURITY.md](SECURITY.md) before running untrusted models or task packs.

## Contributing

PRs welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for dev setup and tests, and [ARCHITECTURE.md](ARCHITECTURE.md) for internals.

## License

MIT. See [LICENSE](LICENSE).
