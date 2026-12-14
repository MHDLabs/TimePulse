# TimePulse Roadmap

This roadmap describes planned work only. Items are not implemented until they are checked off here with evidence in the repository. No implementation dates are promised.

## Phase 1 — Repository Foundation

- [x] Remove the legacy JavaScript/Cloudflare implementation from the working tree (Git history preserved).
- [ ] Establish the Python-first project structure.
- [ ] Define configuration and deployment expectations.
- [x] Document architecture and security.
- [x] Prepare hosting documentation.

## Phase 2 — Telegram Bot Foundation

- [ ] Telegram Bot integration (aiogram, long polling).
- [ ] Owner identification and authorization (configured Telegram user ID).
- [ ] `/start` and onboarding.
- [ ] Contact-sharing workflow (the shared contact must belong to the sender).
- [ ] Central management interface inside the bot.
- [ ] Service registry for pluggable account utilities.

## Phase 3 — Authentication System

- [ ] MTProto integration using Telethon.
- [ ] Login code request (Telegram chooses the delivery mechanism; not always SMS).
- [ ] Secure one-time authentication links (random, single-use, short-lived, owner-bound, stored only as a hash).
- [ ] Short-lived authentication challenges with expiration and rate limiting.
- [ ] Browser-based login form on a temporary HTTPS page.
- [ ] Two-step verification support.
- [ ] Account identity verification against the authorized owner before activation.
- [ ] Encrypted session persistence.
- [ ] Authentication cleanup and expiration (challenges invalidated after use or expiry).

## Phase 4 — TimePulse Service

- [ ] Tehran timezone handling (`Asia/Tehran`).
- [ ] 24-hour clock with standard ASCII digits.
- [ ] Last Name synchronization.
- [ ] Avoid unnecessary profile updates (only update when the value changes).
- [ ] Persistent connection management.
- [ ] `FloodWait` and network error handling (respect Telegram's waits exactly).
- [ ] Service status and controls in Telegram.

## Phase 5 — Hosting and Reliability

- [ ] Bot-Hosting deployment.
- [ ] HTTPS authentication endpoint.
- [ ] Persistent SQLite storage.
- [ ] Environment variable configuration.
- [ ] Graceful shutdown.
- [ ] Automatic recovery.
- [ ] Logging and monitoring (with sensitive-data redaction).
- [ ] Integration testing.

## Phase 6 — Future Services (planned only)

Possible future service categories. None of these are implemented or scheduled:

- Profile and Bio utilities.
- Additional account customization.
- Other Telegram account-management utilities.
