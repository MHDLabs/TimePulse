# TimePulse Roadmap

This roadmap separates the existing implementation from the smaller target scope. A checked item means it exists in the code or has the stated evidence; it does not mean every hosting integration is production-ready.

## Current implementation

- [x] Python single-process application with one asyncio event loop.
- [x] aiogram Telegram bot with private-chat interactions and long polling.
- [x] Telethon authentication with login code and optional two-step verification.
- [x] Short-lived, single-use HTTPS browser sign-in flow.
- [x] AES-256-GCM encryption for persisted Telethon StringSessions.
- [x] SQLite/aiosqlite persistence, schema migrations and user/account ownership.
- [x] Cooperative scheduler and Tehran-time Last Name service.
- [x] Wispbyte deployment guide and a recorded live deployment.
- [x] Owner reports successful live Telegram account connections for the second and third member users on Wispbyte (20 December 2026). Separate service activation and restart recovery for those member accounts remain unverified.
- [x] Existing owner controls for member listing, suspension/reactivation, open registration and a configurable member cap are present in the current development history. They are not the target access model described below.

## Target version: private access for up to five users

- [ ] Require manual owner approval before a new user can connect an account or access bot features.
- [ ] Create a pending access request when a person starts the bot in a private chat.
- [ ] Notify the configured owner and provide simple approve/reject actions.
- [ ] Allow only the configured owner to approve or reject requests.
- [ ] Enforce a maximum of five approved regular users. Pending and rejected requests do not occupy a slot; the owner is not counted as a regular user.
- [ ] Make approval capacity checks atomic so simultaneous approvals cannot exceed five.
- [ ] Allow the owner to view approved users and revoke a user's access.
- [ ] Remove the previous public-registration toggle and configurable member-limit commands from the target interface.
- [ ] Keep all approved users on the same feature set. Do not add plans, tiers, subscriptions, payments or paid features.

## Target version: profile automation

- [ ] Build a central profile engine that composes desired profile values before applying changes.
- [ ] Add Daily Name with daily scheduling, user-selected Unicode styles and per-user timezone.
- [ ] Add Daily Bio with user-managed entries and random or sequential rotation.
- [ ] Add Bio Clock with selectable display styles and a conservative update interval.
- [ ] Add built-in Themes for supported profile text.
- [ ] Add per-user IANA timezone settings.
- [ ] Prevent independent automations from overwriting one another.
- [ ] Skip Telegram profile requests when the desired value already matches the current value.
- [ ] Serialize profile updates per Telegram account and respect Telegram FloodWait responses.

## Target version: restore and reports

- [ ] Capture the original profile values before the first automated change.
- [ ] Track the last values applied by TimePulse.
- [ ] Restore a field only when its current value still matches the last value applied by TimePulse, so manual user changes are not overwritten.
- [ ] Provide user-scoped activity and error history.
- [ ] Ensure one user cannot access another user's reports or profile snapshots.

## Validation and release

- [ ] Test pending, approved and blocked access states.
- [ ] Test owner-only approval/rejection and rejection of unauthorized callbacks.
- [ ] Test concurrent approvals at the five-user capacity boundary.
- [ ] Test account ownership and cross-user isolation.
- [ ] Test Daily Name, Daily Bio, Bio Clock, Themes and timezone behavior.
- [ ] Test composed profile updates and per-account serialization.
- [ ] Test FloodWait, temporary network errors and scheduler recovery after restart.
- [ ] Test Restore against both unchanged automated values and subsequent manual profile edits.
- [ ] Test user-scoped reports.
- [ ] Verify Telegram sign-in, service updates and encrypted session recovery on the target host.
- [ ] Complete a real database backup/restore drill on the target hosting provider.

## Explicit non-goals

The initial product does not include:
- CPU, RAM, disk, host or container resource monitoring;
- resource alerts or automatic resource-based controls;
- advanced administration dashboards or administrative analytics;
- plan tiers, subscriptions, payments or paid feature gates;
- invitations, public self-registration or configurable membership plans;
- horizontal scaling or multiple application replicas.

The initial target is a small, reliable private bot for up to five approved users, not a general-purpose SaaS platform.
