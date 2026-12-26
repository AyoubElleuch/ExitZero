# Contributing to ExitZero

Thanks for helping! Bug reports, docs fixes, new task packs, and provider support are all welcome.

## Dev setup

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt     # macOS/Linux: .venv/bin/python
npm --prefix frontend install
cp .env.example .env                                        # optional for most work
npm run dev
```

`npm run dev` runs:

- Uvicorn with `--reload` on `:8741`
- Vite with hot reload on `http://127.0.0.1:5173`

Open the Vite URL in your browser.

## Tests

Run these before opening a PR. All must pass:

```bash
python -m pytest -q                              # backend (outbound network is blocked by tests/conftest.py)
npm --prefix frontend run typecheck
npm run test:frontend                            # vitest
python -m backend.cli verify-pack core-72        # 72/72 reference checks, no LLM calls
python scripts/check_public_tree.py              # no leaked secrets / local paths in tracked files
```

## Guidelines

- **Keep it real.** UI numbers must come from real events. No fake timers or hardcoded stats.
- **Security first.** Don't weaken the AST guard, Host/Origin checks, request schemas (`extra="forbid"`), or the secret-free sandbox env without discussion. See [SECURITY.md](SECURITY.md).
- **Never commit secrets or personal paths.** Use obvious fakes in tests (e.g. strings containing `canary`).
- **Event schema changes** must update both reducers (Python `backend/state.py` and TypeScript `frontend/src/state`) and regenerate `tests/fixtures/reducer_golden.json` with `python scripts/make_golden_fixture.py`.
- **Task packs:** each task needs a spec, a reference solution, and 4 tests; `verify-pack` must pass. Never weaken tests to make a model pass.
- Keep PRs small and focused. Describe what changed and how you tested it.

## Adding a model or provider

Model profiles live in `config/models.json`, and fallback pricing in `config/pricing_fallback.json`. Providers are wired in `backend/llm.py` and `backend/config.py`.

## Code of conduct

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).
