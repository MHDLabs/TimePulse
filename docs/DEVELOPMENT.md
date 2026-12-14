# Development conventions (planned)

> The Python codebase does not exist yet. These are the conventions the implementation phase must follow; this document contains no implementation code.

## Principles

- **Python-first, async-first.** One `asyncio` application; blocking calls do not belong on the event loop.
- **Modular architecture.** Clear separation between:
  - bot interface (aiogram handlers, keyboards, onboarding),
  - authentication (challenge lifecycle, Telethon login, temporary HTTP form),
  - storage (SQLite schema, encrypted session persistence),
  - services (registered account utilities with start/stop/status boundaries),
  - configuration and logging (shared infrastructure).
- **Type hints** on public functions and module boundaries; keep them honest rather than decorative.
- **Centralized configuration.** All settings come from environment variables through one configuration module that validates early and fails closed on missing or invalid values. No scattered `os.environ` reads, no hardcoded secrets, ports, or owner IDs.
- **Structured logging** with sensitive-data redaction (tokens, codes, passwords, sessions, auth URLs, phone numbers). See [../SECURITY.md](../SECURITY.md).
- **Secure session handling.** Plaintext session material only in memory, only while needed; encrypted before persistence; never logged, committed, or attached to artifacts.
- **Respect Telegram limits.** Handle `FloodWait` by waiting exactly as instructed; avoid unnecessary API calls and profile updates; back off on network errors.

## Dependencies

- Planned stack: aiogram (Bot), Telethon (MTProto), aiohttp (temporary auth server), SQLite (stdlib), `cryptography` (session encryption), pytest (tests).
- Pin dependencies with exact versions in the dependency manifest chosen at implementation time, and update them deliberately with changelog review — no floating "latest" installs in production.
- Prefer the standard library and small, maintained libraries over heavy frameworks; the app must stay light enough for modest hosting.

## Testing conventions

- pytest for unit tests; authentication challenge logic, contact/owner validation, time formatting, and update-avoidance logic are priority unit-test targets.
- Integration tests must not use a real account, real session, or real credentials; use fakes/mocks for Telegram boundaries.
- A feature is not "done" from unit tests alone when it depends on live Telegram or hosting behavior; verify the real flow and record what was actually checked.

## Repository conventions

- Documentation in English (`README.md`, `docs/`) and Persian (`README-fa.md`) must describe the same project status; update both when status changes.
- Never claim planned features are implemented. Mark planned work as planned in README, roadmap, and docs.
- Secrets and runtime data are git-ignored (`.env`, `data/`, `*.sqlite3`, `*.session`); check `git status` before committing.
- Keep commits focused and messages meaningful; do not mix documentation, cleanup, and feature work in one commit.
