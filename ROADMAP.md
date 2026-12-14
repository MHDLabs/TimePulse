# TimePulse Roadmap

Checked items mean the code exists. Where behavior still needs live verification, the unchecked items in Phase 5 say so explicitly. Deployment configuration and real Telegram account tests require operator-provided credentials.

## Phase 0: Documentation and architecture

- [x] Remove the legacy JavaScript/Cloudflare implementation from the working tree while preserving Git history.
- [x] Define the Python one-process runtime.
- [x] Define the multi-user-ready relational model with owner-only version 1 policy.
- [x] Define the authentication, session encryption and reverse-proxy security requirements.
- [x] Document Bot-Hosting deployment expectations.

## Phase 1: Python foundation

- [x] Add Python entry point and package structure.
- [x] Add centralized environment validation.
- [x] Add SQLite connection management, WAL, foreign keys and serialized transactions.
- [x] Add the initial schema migration and owner bootstrap.
- [x] Add explicit owner/account/service relationships and repository-style database boundaries.
- [x] Add AES-256-GCM session encryption and token hashing.
- [x] Add tests for time formatting, configuration, encryption and schema ownership constraints.
- [x] Run the test suite with all pinned dependencies installed in an isolated Python 3.12 environment (34 tests passing, including database and migration tests).

## Phase 2: Telegram bot

- [x] Integrate aiogram with long polling.
- [x] Enforce `OWNER_TELEGRAM_ID` on every handler.
- [x] Implement `/start`, `/status`, `/cancel`, Contact Sharing and inline management controls.
- [x] Keep bot handlers separate from authentication and service implementation.

## Phase 3: Account authentication

- [x] Add temporary Telethon in-memory clients.
- [x] Request Telegram login codes without terminal interaction.
- [x] Add owner-bound, single-use, short-lived browser links.
- [x] Keep link and browser session tokens hashed in the database.
- [x] Add the temporary aiohttp authentication page.
- [x] Add login code and two-step verification handling.
- [x] Verify the final Telegram account ID against the configured owner.
- [x] Encrypt persisted StringSessions and restore active clients after restart.
- [x] Invalidate pending login flows on restart.
- [x] Add remote logout confirmation and revocation-pending recovery state.

## Phase 4: Core and first service

- [x] Add the service scheduler and wake-up signaling.
- [x] Add the Last Name service using `Asia/Tehran` and ASCII `HH:MM` output.
- [x] Skip profile changes when the existing last name already matches.
- [x] Handle FloodWait with a service-specific cooldown.
- [x] Add bot controls to enable, disable, inspect and disconnect.

## Phase 5: Hosting and operations

- [x] Add Bot-Hosting-compatible `main.py`, `requirements.txt` and `SERVER_PORT` handling.
- [x] Bind the temporary HTTP server to `0.0.0.0`.
- [x] Validate canonical Host, HTTPS forwarding and browser Origin.
- [x] Add SQLite online backup utility with retention.
- [ ] Install pinned dependencies in a clean Python 3.14 target runtime and run the full test suite there.
- [ ] Clear the lint and format debt: `ruff check .` and `ruff format --check .` do not pass yet, and no CI gates them.
- [ ] Add dedicated tests for the bot, web-auth, auth-service and scheduler layers.
- [ ] Perform and document a database backup restore drill.
- [ ] Configure deployment secrets, public HTTPS domain and persistent storage.
- [ ] Complete real Telegram login, 2FA, Restart recovery and remote logout tests on the target host.
- [x] Confirm the public GitHub `main` branch contains the implementation.
- [ ] Deploy from the public repository link and verify the deployment.

## Future: Multi-user access

- [ ] Define invitation/registration policy and identity verification.
- [ ] Add roles, quotas, service limits and user lifecycle controls.
- [ ] Add per-user account limits and user-facing isolation tests.
- [ ] Revisit PostgreSQL before introducing multiple application processes or hosts.

## Release gate

TimePulse is not considered production-ready until every unchecked hosting/integration item above is complete. A successful import/build is not proof that Telegram authentication, public HTTPS, persistent storage or session recovery works on a live deployment.
