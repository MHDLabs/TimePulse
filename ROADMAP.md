# TimePulse Roadmap

This roadmap describes planned work. An item is complete only when the corresponding code, tests, or documentation exists in the repository and the result has been verified. No delivery dates are promised.

## Phase 0 — Documentation and design

- [x] Remove the legacy JavaScript/Cloudflare implementation from the working tree while preserving Git history.
- [x] Document the Python product direction and one-process runtime.
- [x] Document the authentication security model.
- [x] Document Bot-Hosting network and persistence expectations.
- [x] Define a multi-user-ready database model with a single-owner version 1 policy.
- [ ] Review and approve the final documentation set before implementation.

## Phase 1 — Python foundation

- [ ] Create the Python package structure and application entry point.
- [ ] Add centralized configuration validation and .env.example.
- [ ] Add structured logging and secret redaction.
- [ ] Add SQLite/aiosqlite connection management.
- [ ] Add the initial schema migration and migration runner.
- [ ] Add owner bootstrap and owner-scoped repositories.
- [ ] Add unit tests for configuration, migrations, constraints, and tenant isolation.
- [ ] Add linting and formatting configuration.

## Phase 2 — Telegram bot foundation

- [ ] Integrate aiogram with long polling.
- [ ] Implement owner identification and authorization using OWNER_TELEGRAM_ID.
- [ ] Implement /start and safe onboarding.
- [ ] Implement self-contact sharing and sender/contact validation.
- [ ] Add the main bot menu and basic status views.
- [ ] Keep handlers thin and route operations through application services.

## Phase 3 — Authentication

- [ ] Add Telethon client management and in-memory pending login clients.
- [ ] Request login codes without interactive terminal prompts.
- [ ] Add random, single-use, short-lived, owner-bound browser links.
- [ ] Add hashed link and browser-session token storage.
- [ ] Add the temporary aiohttp browser flow over the platform HTTPS Edge.
- [ ] Add code submission and two-step verification.
- [ ] Add rate limits, attempt limits, Origin/Host checks, and safe headers.
- [ ] Verify the logged-in Telegram identity before accepting a session.
- [ ] Encrypt StringSession material with AES-256-GCM before persistence.
- [ ] Invalidate pending challenges on restart, expiry, failure, and cancellation.
- [ ] Test success, failure, expiry, replay, mismatch, and restart scenarios.

## Phase 4 — Core lifecycle and service registry

- [ ] Implement application startup and graceful shutdown.
- [ ] Implement account restoration and identity verification.
- [ ] Implement the static service registry.
- [ ] Implement the scheduler and per-service-instance overlap prevention.
- [ ] Persist service enablement and runtime status.
- [ ] Recover enabled services only after account validation.

## Phase 5 — First service: Tehran-time Last Name

- [ ] Implement Asia/Tehran time handling.
- [ ] Format 24-hour time with ASCII digits.
- [ ] Read current profile and skip unchanged values.
- [ ] Update Last Name at the validated schedule.
- [ ] Respect Telegram FloodWait exactly.
- [ ] Isolate network errors and per-account service failures.
- [ ] Add bot controls for enable, pause, resume, and status.
- [ ] Add unit tests and fake-client integration tests.

## Phase 6 — Hosting and reliability

- [ ] Adapt the selected Bot-Hosting template's install/startup contract.
- [ ] Bind aiohttp to 0.0.0.0:$SERVER_PORT.
- [ ] Verify the canonical HTTPS domain and reverse-proxy behavior.
- [ ] Verify persistent SQLite storage and restart recovery.
- [ ] Add SQLite-consistent backup/export and restore verification.
- [ ] Verify session key backup and recovery separately.
- [ ] Test graceful shutdown and automatic process restart.
- [ ] Perform a real owner login and service test on the host.
- [ ] Document only the checks that were actually completed.

## Phase 7 — Future multi-user support

Not part of the first release. Before enabling it:

- [ ] Implement explicit registration or invitation policy.
- [ ] Define owner/admin/member roles and permissions.
- [ ] Add per-user and per-account quotas.
- [ ] Add account ownership verification for each user.
- [ ] Add cross-user isolation tests for every repository and service action.
- [ ] Add per-user rate limits and abuse controls.
- [ ] Review resource usage and whether SQLite still fits the deployment model.
- [ ] Consider PostgreSQL before introducing multiple app processes or hosts.

## Future service ideas

These are possibilities only, not scheduled commitments:

- Profile and Bio utilities.
- Additional account customization.
- Other Telegram account-management utilities.
