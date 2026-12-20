# TimePulse Roadmap

Checked items mean the code exists. As reported by the owner on 20 December 2026, the second and third member accounts have connected successfully on the live Wispbyte deployment; separate Last Name activation and restart recovery checks for those accounts remain open.

## Phase 0: Documentation and architecture

- [x] Remove the legacy JavaScript/Cloudflare implementation from the working tree while preserving Git history.
- [x] Define the Python one-process runtime.
- [x] Define the multi-user relational model with explicit user/account/service ownership.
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
- [x] Register users from private `/start` and resolve every handler against the sender's own user record.
- [x] Implement `/start`, `/status`, `/cancel`, Contact Sharing and inline management controls.
- [x] Keep bot handlers separate from authentication and service implementation.

## Phase 3: Account authentication

- [x] Add temporary Telethon in-memory clients.
- [x] Request Telegram login codes without terminal interaction.
- [x] Add requester-bound, single-use, short-lived browser links.
- [x] Keep link and browser session tokens hashed in the database.
- [x] Add the temporary aiohttp authentication page.
- [x] Add login code and two-step verification handling.
- [x] Verify the final Telegram account ID against the requesting user's stored Telegram ID.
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
- [x] Run the full test suite on Python 3.14 in CI (matrix with Python 3.12; [CI run #3](https://github.com/MHDLabs/TimePulse/actions/runs/49388299801) passed on both).
- [ ] Clear the lint and format debt: `ruff check .` and `ruff format --check .` do not pass yet. CI gates the test suite, but it does not gate Ruff.
- [x] Add dedicated regression tests for bot access/menu contracts, browser authentication state transitions, web-auth HTTP boundaries, and scheduler success/failure paths.
- [x] Add automated CI coverage for SQLite online backup, retention and restore compatibility.
- [ ] Perform and document a real database backup/restore drill on the target hosting provider.
- [ ] Configure deployment secrets, public HTTPS domain and persistent storage.
- [ ] Complete real Telegram login, 2FA, Restart recovery and remote logout tests on the target host.
- [x] Confirm the public GitHub `main` branch contains the implementation.
- [x] Deploy from the public repository link and verify the initial owner deployment on Wispbyte.
- [x] Confirm successful live Telegram account connection for the second and third member users on Wispbyte (owner-reported, 20 December 2026).
- [ ] Verify Last Name activation and restart recovery independently for both member accounts.

## Phase 6: Multi-user access

- [x] Enable open self-registration through private `/start`.
- [x] Preserve one configured owner and assign `member` role to new users.
- [x] Bind contact sharing and final MTProto identity verification to the requesting user.
- [x] Enforce one Telegram account per TimePulse user and unique Telegram account ownership.
- [x] Add multi-user database isolation tests for accounts, services and scheduler queries.
- [x] Add login identity-binding regression tests.
- [x] Verify live Telegram account connections for the second and third member users on Wispbyte (owner-reported, 20 December 2026).
- [ ] Verify Last Name service activation and restart recovery for those member accounts.
- [x] Add owner-managed member listing, per-member details, suspension/reactivation, public registration control and a member capacity limit.
- [ ] Add invitation/approval mode if required.
- [ ] Revisit PostgreSQL before introducing multiple application processes or hosts.

## Release gate

TimePulse is not considered production-ready until every unchecked hosting/integration item above is complete. A successful import/build is not proof that Telegram authentication, public HTTPS, persistent storage or session recovery works on a live deployment.
