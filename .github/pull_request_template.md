## What & why

<!-- What does this change, and why? Link issues with "Fixes #123". -->

## How I tested

- [ ] `python -m pytest -q`
- [ ] `npm run test:frontend` and `npm --prefix frontend run typecheck`
- [ ] `python -m backend.cli verify-pack core-72` (if tasks/sandbox touched)
- [ ] Manually ran `npm start` (if UI/launcher touched)

## Checklist

- [ ] No secrets, personal paths, or real API keys in code, tests, or screenshots
- [ ] Security guards (AST guard, Host/Origin checks, request schemas) not weakened, or discussed in an issue first
- [ ] Event schema changes are mirrored in both Python and TS reducers, and the golden fixture is regenerated
- [ ] `CHANGELOG.md` updated for user-facing changes
