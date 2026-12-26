# Security Policy

## Intended use

ExitZero is a **local, single-user developer tool**.

- The backend binds to `127.0.0.1:8741` and has **no authentication**. Anyone who can reach the port can start paid model runs and change your saved API keys.
- **Do not** bind it to `0.0.0.0`, publish the port from Docker, or expose it through a tunnel (ngrok, Cloudflare Tunnel, etc.).
- The public/static deployment (`npm run build:static`) contains **no backend**. It only plays scrubbed recordings.

Built-in protections against hostile web pages and other sites:

- Host allow-list (protects against DNS rebinding)
- Origin check on all state-changing requests and on WebSockets
- JSON-only POST bodies (forces a CORS preflight, which fails)
- strict request schemas
- a Content Security Policy

## Running LLM-generated code

Generated code is executed locally by `pytest`. ExitZero limits the risk with:

- an AST guard: blocks `os`, `subprocess`, `open`, `eval`, dunder access, …
- a secret-free child environment: API keys are never passed to test processes
- per-attempt timeouts plus process-tree kill and memory limits (Windows Job Objects / POSIX process groups)
- fresh, pristine test files for every attempt

These are **guardrails, not a hardened sandbox** (no VM, container, or syscall filtering). Use a VM or container if you run untrusted models, custom task packs, or prompts you didn't write.

## Secrets

- API keys live in `.env`, which is git-ignored. Never commit it.
- The API only returns masked keys (e.g. `sk-o****56`).
- `backend.cli export` scrubs secrets, usernames, hostnames, and local paths, and refuses to write a bundle if anything leaks.
- Run `python scripts/check_public_tree.py` before publishing changes.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's **Security → Report a vulnerability** (private advisory) on this repository. Include:

- steps to reproduce
- affected version or commit
- impact

You should get a response within 7 days.

## Supported versions

Only the latest release on `main` receives security fixes.
