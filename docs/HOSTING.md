# Hosting (planned)

> The Python application is not implemented yet, so there is nothing to deploy today. This document records the selected hosting target and the deployment expectations for the implementation phase.

## Selected target

Bot-Hosting Python Telegram bot template:
<https://bot-hosting.net/dash/templates/view/telegram-bot-starter-python>

Check that page (and the platform's current documentation) for up-to-date plan, resource, and policy details before deploying; this document deliberately does not hardcode pricing, free-tier limits, or renewal policies, which change over time.

## Deployment shape

- **One Python application, one process.** The bot, the MTProto client, the temporary authentication HTTP server, and the scheduler share one coordinated `asyncio` runtime.
- **Telegram long polling** for the bot — no public webhook endpoint is required for bot updates.
- **Single public port.** The temporary HTTPS authentication endpoint is served by the same application on the port the platform provides through its port environment variable. Never hardcode a port.
- **Persistent data directory.** The SQLite database (encrypted session + service state) must live on persistent storage so restarts and redeploys do not destroy the login.
- **Restart handling.** On restart the application reloads configuration, decrypts the stored session, reconnects MTProto, and resumes services; graceful shutdown closes connections and flushes state cleanly.
- **Backups.** Back up the persistent data directory as sensitive material: it contains an encrypted account-level credential. Keep backups encrypted and separate from the encryption key. See [../SECURITY.md](../SECURITY.md).

## Environment variables (planned)

```env
BOT_TOKEN=
OWNER_TELEGRAM_ID=
API_ID=
API_HASH=
SESSION_ENCRYPTION_KEY=
PUBLIC_BASE_URL=
DATABASE_PATH=data/timepulse.sqlite3
AUTH_LINK_TTL=300
```

| Variable | Purpose |
| --- | --- |
| `BOT_TOKEN` | Telegram Bot API token from BotFather. |
| `OWNER_TELEGRAM_ID` | The only Telegram user ID allowed to manage the bot and bind a session. |
| `API_ID` / `API_HASH` | Telegram MTProto application credentials. |
| `SESSION_ENCRYPTION_KEY` | Key used to encrypt the stored MTProto session. |
| `PUBLIC_BASE_URL` | Public HTTPS base URL used to build temporary authentication links. |
| `DATABASE_PATH` | Path to the SQLite database inside the persistent data directory. |
| `AUTH_LINK_TTL` | Authentication link lifetime in seconds (planned default 300). |

Set real values only in the hosting platform's environment/secret settings. Never commit them to Git, and never publish them in logs, issues, or artifacts. The platform's own port variable is read at runtime and is not part of this list.

## Deployment verification (for the implementation phase)

A deployment is only considered working after checking, on the real host:

1. The process starts with the configured environment and no missing-variable errors.
2. The bot answers the owner in Telegram and refuses other users.
3. The authentication link opens over HTTPS and completes a real login for the owner account.
4. The first service performs a real profile update.
5. A restart preserves the session and service state without re-login.
