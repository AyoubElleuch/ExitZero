# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Infron profiles for DeepSeek V4 Flash, GPT-4o mini and GPT-5 mini with separate credentials and spend tracking.

## [0.5.0] - 2026-12-27

First public preview release.

### Added
- 10-lane parallel LLM coding swarm with local LPT scheduling, AIMD concurrency control, and up to 2 automatic repair attempts fed by real `pytest` tracebacks.
- Three built-in 72-check task packs (18 pure-Python tasks × 4 unit tests each): `core-72` (Default), `hard-72` (Hard), and `extreme-72` (Extra Hard), plus custom pack support with `.exitzero-pack.json` export/import.
- Real-time HUD (React + WebSocket) with 10-lane timeline dot matrix, live dispatch/merge wires, 72-hex `pytest` grid, run log, cost/checks/wall/tokens meter, pack benchmark leaderboard, and code/diff/pytest inspector drawer.
- Side-by-side Model Diff modal comparing runs with percentage deltas.
- Multi-provider model picker (496+ models): OpenRouter, OpenAI, Google Gemini, Anthropic, and custom OpenAI-compatible servers (Ollama, LM Studio, vLLM) with live per-1M-token pricing and favorites.
- Local execution guards: AST import/call guard, secret-free subprocess environment, per-test timeouts, and memory/process-tree limits (Windows Job Objects / POSIX process groups).
- Clean-room review stage re-running passing solutions in a fresh directory against untouched tests.
- Append-only `events.jsonl` recording, in-HUD replay scrubbing, scrubbed export bundles, and static replay site build (`npm run build:static`).
- Headless CLI runner and CI regression gate workflow (`.github/workflows/exitzero-eval.yml`).
- One-command launcher (`npm start` / `start.bat`) opening a borderless Edge/Chrome app window with automatic frontend build and Python/venv preflight checks.
- Adaptive light/dark ExitZero SVG logo and theme picker.
- `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, CI workflow, release workflow, and issue/PR templates.
