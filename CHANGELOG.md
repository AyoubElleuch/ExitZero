# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [1.0.0] - Unreleased

First public release.

### Added
- 10-lane parallel LLM swarm with LPT scheduling, AIMD concurrency, and up to 2 repair attempts from real pytest tracebacks.
- `core-72` task pack: 18 stdlib tasks × 4 tests.
- Real-time HUD (React + WebSocket) with timeline, lanes, checks grid, cost meter, bench, and inspector.
- Multi-provider support: OpenRouter, OpenAI, Gemini, Anthropic, and custom OpenAI-compatible servers.
- Local sandbox: AST guard, secret-free env, timeouts, and memory/process-tree limits (Windows Job Objects / POSIX process groups).
- Clean-room review stage.
- Append-only `events.jsonl` recording, replay, scrubbed export, and a zero-backend static replay site.
- One-command launch (`npm start` / `start.bat`) that opens a borderless Edge/Chrome app window.
- Launcher preflight: auto-installs frontend deps, gives clear Python/venv guidance, detects port conflicts, and hints when `.env` is missing.
- `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, CI workflow, and issue/PR templates.
