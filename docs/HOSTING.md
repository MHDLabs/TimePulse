# Hosting Guide

> TimePulse is not deployable yet. This document records the intended Bot-Hosting setup and the operational constraints that the implementation must satisfy.

## Selected target

[Bot-Hosting Python Telegram bot template](https://bot-hosting.net/dash/templates/view/telegram-bot-starter-python)

Re-check the template, current plan limits, platform policy, runtime version, and startup command immediately before deployment. Do not assume resource limits or pricing from an old setup.

## Process and network

Run one Python process containing aiogram using outbound long polling, the active Telethon client manager, the temporary aiohttp authentication server, the service scheduler, and SQLite/aiosqlite repositories.

The bot does not need an inbound webhook port. The temporary browser authentication page uses the platform's primary web port.

Bot-Hosting assigns the primary port through SERVER_PORT. The app must read that variable at startup and bind aiohttp to 0.0.0.0. Never hard-code a port or bind only to 127.0.0.1.

## HTTPS and reverse proxy

The platform Edge handles the visitor's HTTPS connection and forwards plain HTTP to the deployment's primary port. Do not configure a second TLS listener inside aiohttp for that same port.

Required application behavior:

- Configure a canonical PUBLIC_BASE_URL beginning with https://.
- Generate authentication links only from that configured base URL, never from request Host headers.
- Accept only the expected public hostname.
- Require the expected forwarded HTTPS context from the platform Edge for browser authentication routes.
- Do not treat X-Forwarded-For as authentication or as a trusted identity claim.
- Do not expose authentication credentials in URLs, access logs, or request-body logs.
- Do not set a cookie Domain attribute on the shared platform domain. Use a host-only __Host- cookie.

The platform's primary node address may also be reachable directly without Edge TLS. The application must not assume that every connection to its port is encrypted. The browser flow must use the canonical HTTPS domain and reject non-HTTPS access.

## Planned environment

| Variable | Purpose |
| --- | --- |
| BOT_TOKEN | Telegram Bot API token. |
| OWNER_TELEGRAM_ID | Only user authorized in version 1. |
| API_ID | Telegram MTProto application ID. |
| API_HASH | Telegram MTProto application hash. |
| SESSION_ENCRYPTION_KEY | Base64-encoded random 32-byte AES key. |
| SESSION_ENCRYPTION_KEY_ID | Non-secret key identifier stored with ciphertext. |
| PUBLIC_BASE_URL | Canonical public HTTPS base URL. |
| DATABASE_PATH | Default: data/timepulse.sqlite3. |
| AUTH_LINK_TTL | Link lifetime in seconds; default: 300. |
| AUTH_MAX_ATTEMPTS | Authentication attempt limit; default: 5. |
| LOG_LEVEL | Logging verbosity; default: INFO. |
| SERVER_PORT | Assigned by Bot-Hosting; read at runtime. |

Set secrets in the hosting Environment/Secrets panel, not in Git or uploaded files. The encryption key must be retained separately and securely; losing it makes stored sessions unreadable.

Generate a key locally with a cryptographically secure random source. For example:

~~~sh
python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
~~~

Do not regenerate the key on each restart. A stable key is required to decrypt existing sessions.

## Persistent files

Store the database under the platform's persistent deployment files, for example data/timepulse.sqlite3. Keep the directory out of Git.

SQLite in WAL mode may create -wal and -shm companion files. Do not delete them while the database is active. For routine backups, use SQLite's online backup API or stop/checkpoint the database and copy a consistent snapshot.

Platform restore points include deployment files, including SQLite files, but may capture a database during a write. If restoring a raw SQLite backup, restore the matching database and WAL/SHM files together. Keep a separate, tested SQLite-consistent export for critical data. Environment variables are configured in the hosting dashboard, not in the file backup.

Backups contain encrypted account credentials. Encrypt exports, restrict access, and never store the encryption key beside the database.

## Startup and recovery

On every process start:

1. Validate configuration.
2. Open SQLite and apply migrations.
3. Validate the configured owner record.
4. Invalidate pending authentication challenges from the previous process; pending Telethon login state is memory-only.
5. Restore each active account session from encrypted storage.
6. Verify Telethon authorization and account identity.
7. Start aiohttp on 0.0.0.0:$SERVER_PORT.
8. Start bot long polling.
9. Resume enabled services only for accounts that passed identity validation.

If session decryption or identity verification fails, mark the account as requiring re-authentication and keep its services stopped.

## Graceful shutdown

On termination, stop accepting new authentication requests, stop scheduling service work, await active tasks, persist updated session material through the encrypted storage layer, disconnect Telethon clients, stop aiogram polling, close aiohttp, and close database connections.

Do not delete the database or encryption key as part of ordinary shutdown.

## Deployment verification checklist

A deployment is not considered operational until the following are verified on the real host:

1. The process reads SERVER_PORT and listens on 0.0.0.0.
2. The canonical domain opens the temporary auth page over HTTPS.
3. The browser flow rejects unexpected hosts and non-HTTPS access.
4. The bot responds to the configured owner and refuses another Telegram user.
5. A real login completes without sending credentials through Telegram chat.
6. The stored session is encrypted and no plaintext session file is created.
7. The first service performs the intended profile update and respects FloodWait.
8. A restart restores the account and service state without an unintended re-login.
9. A SQLite-consistent backup can be restored and the session can be decrypted with the separately held key.

Record what was actually tested. Do not claim a live login or hosting check based only on local unit tests.
