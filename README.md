# ⏰ TimePulse

**TimePulse is a lightweight, private Telegram profile automation bot.** The owner manually approves people who start the bot. Up to five approved users can use the bot at the same time, and every approved user gets the same features.

The Telegram bot is the control interface. A short-lived HTTPS page is used only to complete Telegram account sign-in. Each user can connect only their own Telegram account.

> **Scope of the next version:** manual user approval, a five-user capacity limit, equal feature access and no resource-monitoring system. This branch updates documentation only; it does not implement these behaviors in application code.

## Product scope

- A person starts the bot in a private chat and waits for the owner to approve access.
- Only approved users can connect a Telegram account or use the bot's features.
- The service supports up to five approved users at the same time. The owner is the administrator and is not counted as a regular user slot.
- All approved users have the same capabilities. There are no plans, subscriptions, payments, tiers or paid features.
- The owner can approve or reject pending requests, view approved users and revoke access.
- There is no resource monitor, server CPU/RAM/storage dashboard, advanced administration panel or administrative analytics.

## User features

The target profile automation features are:

- **Daily Name:** change the configured profile name on a daily schedule, with selectable Unicode styles.
- **Daily Bio:** rotate or randomly select entries from the user's own Bio list.
- **Bio Clock:** include a clock in the Bio and refresh it at a conservative interval.
- **Themes:** choose built-in styles and apply them to supported profile text.
- **Timezone:** choose an IANA timezone independently for the user's schedule.
- **Restore:** save the original profile values before automation and offer a safe restore.
- **Reports:** show each user their own recent automation activity and errors.
- **Photo Grid (planned):** use a static Mini App to slice an image into ordered 4:5 tiles, review the final grid in the bot chat, publish permanent profile Stories through the user's own Telegram account, and replace or delete previous Stories only after explicit confirmation. See [Photo Grid specification](docs/PHOTO_GRID.md); this feature is not implemented yet.

A central profile engine must compose the desired name and Bio before sending an update. Independent automation jobs must not overwrite one another. Restore must not overwrite a manual profile change made after TimePulse last updated that field.

Unicode styles are character variants, not fonts installed in Telegram.

## Access model

| State | Behavior |
|---|---|
| Pending | The person started the bot; owner approval is required. |
| Approved | Can connect their own Telegram account and use all features. |
| Blocked | Cannot use the bot until the owner grants access again. |

Expected flow:

1. A person sends /start in a private chat.
2. TimePulse creates a pending access request and notifies the configured owner.
3. The owner approves or rejects the request.
4. After approval, the user can share their own Telegram contact and complete sign-in through the HTTPS browser page.
5. The user configures and controls their own profile automations.

The initial capacity is five approved regular users. Pending and rejected requests do not occupy a slot. The owner can approve another request after an existing user's access is revoked. Capacity must be checked atomically when approving requests so concurrent approvals cannot exceed the limit.

The only owner controls required for this scope are:
- Approve or reject a pending access request.
- View the approved-user list.
- Revoke a user's access.

## Current implementation versus target

The current main branch includes:
- aiogram 3 bot with private-chat interactions and long polling;
- Telethon authentication with login code and optional two-step verification;
- a short-lived, single-use HTTPS browser sign-in flow;
- AES-256-GCM encryption for persisted Telethon StringSessions;
- SQLite/aiosqlite storage, migrations and user/account ownership;
- a cooperative scheduler and the existing Tehran-time Last Name service;
- a hosting-neutral HTTP listener and a documented Wispbyte deployment;
- the earlier open self-registration and owner-managed registration/member controls.

The following target behavior still requires implementation:
- manual approval before account connection and bot feature access;
- the fixed five-approved-user capacity;
- Daily Name, Daily Bio, Bio Clock, Themes and per-user Timezone settings;
- the central profile composition/update engine;
- safe profile snapshots and Restore;
- per-user activity reports;
- Photo Grid Mini App, ordered Story publishing, confirmed replacement and delete-all workflows.

Do not treat this documentation update as evidence that these target features are implemented or deployed.

## Runtime and hosting

TimePulse is designed as one Python process with one asyncio event loop and one persistent local SQLite database. The bot, temporary authentication page, Telethon clients and scheduler run together.

The Wispbyte setup is documented in [Wispbyte Free Hosting Guide](docs/WISPBYTE_FREE_HOSTING.md). Other provider requirements are in [Hosting Guide](docs/HOSTING.md).

Do not run multiple replicas against the same SQLite database. Horizontal scaling is outside the initial five-user scope.

## Environment variables

| Variable | Required | Description |
|---|---:|---|
| BOT_TOKEN | Yes | Telegram Bot API token. |
| OWNER_TELEGRAM_ID | Yes | Numeric Telegram ID of the single owner/admin. |
| API_ID | Yes | Numeric Telegram MTProto API ID. |
| API_HASH | Yes | Private Telegram API Hash. |
| SESSION_ENCRYPTION_KEY | Yes | URL-safe Base64 encoding of exactly 32 random bytes. |
| SESSION_ENCRYPTION_KEY_ID | Yes | Stable, non-secret identifier for the active encryption key. |
| PUBLIC_BASE_URL | Yes | Canonical public HTTPS origin, without path, query or fragment. |
| DATABASE_PATH | No | Defaults to data/timepulse.sqlite3. |
| SERVER_PORT | Hosted only | Primary port allocated by the hosting provider. |
| AUTH_LINK_TTL | No | Defaults to 300 seconds; supported range is 60–1800. |
| AUTH_MAX_ATTEMPTS | No | Defaults to five failed code/password attempts. |
| LOG_LEVEL | No | Defaults to INFO. |

Keep real secret values out of Git. Losing the session encryption key makes persisted sessions unrecoverable.

## Tests and release expectations

CI is the source of truth for build and test verification. The target release must test:
- pending, approved and blocked access states;
- approval and rejection by the configured owner only;
- concurrent approval attempts at the five-user limit;
- rejection of feature and account actions for unapproved users;
- isolation between users and their Telegram accounts;
- daily schedule and timezone behavior;
- composition of Daily Name, Daily Bio and Bio Clock without field conflicts;
- FloodWait and temporary network failures;
- safe Restore when the profile was manually changed;
- per-user report isolation;
- scheduler recovery after process restart.

## Security notes

A Telethon session grants account-level access, not only profile-edit permission. Login codes and two-step verification passwords must be entered only in the HTTPS browser flow, never in the bot chat. Do not log phone numbers, login codes, passwords or session strings.

Each account must belong to the approved TimePulse user whose Telegram identity is being verified. Keep the database, backups and encryption key protected. Store a protected copy of the encryption key separately from database backups.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Database design](docs/DATABASE.md)
- [Authentication flow](docs/AUTHENTICATION.md)
- [Development guide](docs/DEVELOPMENT.md)
- [General hosting guide](docs/HOSTING.md)
- [Wispbyte free hosting guide](docs/WISPBYTE_FREE_HOSTING.md)
- [Other-provider deployment checklist](docs/DEPLOYMENT_CHECKLIST.md)
- [Roadmap](ROADMAP.md)
- [Telegram Profile Photo Grid](docs/PHOTO_GRID.md)
- [Persian README](README-fa.md)

## License

MIT © MHDLabs.
