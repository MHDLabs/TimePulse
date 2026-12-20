# Hosting Guide

## Verified deployment: Wispbyte free Python hosting

A live Wispbyte free-tier deployment was completed on 14 December 2026. The deployed bot completed owner authentication through the HTTPS browser flow, and the existing Last Name service was enabled and confirmed working.

According to the owner, the second and third member accounts also completed Telegram account connection on the same instance on 20 December 2026. Separate Last Name activation and restart-recovery checks for those accounts have not been independently confirmed.

For the exact Wispbyte panel setup, private timepulse.env format, persistent encryption-key handling, automatic-pull Startup Command, port/subdomain requirements and observed troubleshooting steps, use [Wispbyte Free Hosting](WISPBYTE_FREE_HOSTING.md).

This evidence applies to the recorded Wispbyte instance only. It does not imply that another Wispbyte node or another hosting provider has identical routing or runtime behavior.

The new product target is manual owner approval, up to five approved regular users, equal feature access and no resource-monitoring system. The documentation branch does not implement these changes in application code. Until a new implementation is merged and pulled by the server, the live deployment continues to run the version currently on main.

## Alternative target: Bot-Hosting

The following sections describe the separate Bot-Hosting Python application runtime and public GitHub deployment flow.

- [Create a deployment](https://bot-hosting.net/docs/guides/create-a-deployment)
- [Deploy from GitHub](https://bot-hosting.net/docs/guides/clone-a-github-repository)
- [Set up a deployment](https://bot-hosting.net/docs/guides/set-up-a-deployment)
- [Network and ports](https://bot-hosting.net/docs/deployments/network-and-ports)

Re-check the provider's current runtime, storage and network behavior before deployment. A successful Wispbyte deployment does not verify Bot-Hosting compatibility.

## Deployment configuration

1. Choose Application.
2. Choose GitHub and enter the public repository URL: https://github.com/MHDLabs/TimePulse
3. Select the intended branch. Use main only after the desired implementation has been merged there.
4. Select Python 3.11 or newer. Python 3.14.10 was used successfully on the separate Wispbyte deployment; Bot-Hosting-specific compatibility must be verified independently.
5. Use main.py as the entry file and install dependencies from requirements.txt.
6. Add the required environment values through the provider's environment settings. Mark credentials and encryption material as secrets.
7. Activate a public HTTPS domain.
8. Set PUBLIC_BASE_URL to the exact HTTPS origin.
9. Keep the SQLite database on persistent deployment storage.
10. Start the process and inspect its logs.

## Process and network

One Python process runs aiogram long polling, Telethon clients, the temporary aiohttp authentication page, the scheduler and SQLite. Long polling is outbound and does not require an inbound Telegram webhook port.

The application reads SERVER_PORT and binds the HTTP listener to 0.0.0.0. Do not hard-code the port or bind only to 127.0.0.1.

Use one application process and one persistent SQLite database file. Do not run multiple replicas against the same SQLite file. Horizontal scaling is outside the initial five-user scope.

## HTTPS edge

The public browser connects over HTTPS to the hosting provider's Edge. Edge terminates TLS and forwards the request to the application. The app does not install a second TLS listener on the primary port.

The browser authentication flow requires:
- canonical PUBLIC_BASE_URL beginning with https://;
- exact Host validation;
- X-Forwarded-Proto: https;
- matching Origin for browser POST requests;
- a host-only Secure and HttpOnly cookie;
- no login secrets in URL query strings, request paths or logs.

Verify the provider's forwarded headers on the real deployment. Do not expose a direct node IP/port as the authentication URL. The unauthenticated /health endpoint proves only that the HTTP listener is reachable.

## Environment

Set the values listed in [README.md](../README.md#environment-variables) or [README-fa.md](../README-fa.md#متغیرهای-محیطی).

Required values:
- BOT_TOKEN: Telegram bot token.
- OWNER_TELEGRAM_ID: numeric Telegram ID of the single owner.
- API_ID and API_HASH: Telegram MTProto application credentials.
- SESSION_ENCRYPTION_KEY: URL-safe Base64 encoding of 32 random bytes.
- SESSION_ENCRYPTION_KEY_ID: stable, non-secret key identifier.
- PUBLIC_BASE_URL: canonical public HTTPS origin.

Optional values:
- DATABASE_PATH defaults to data/timepulse.sqlite3.
- AUTH_LINK_TTL defaults to 300 seconds.
- AUTH_MAX_ATTEMPTS defaults to five failed attempts.
- LOG_LEVEL defaults to INFO.

SERVER_PORT is supplied by the hosting platform on hosted deployments.

## Persistence and recovery

Keep data/timepulse.sqlite3 on the deployment's persistent filesystem. SQLite may also create -wal and -shm files while it is active.

Create consistent backups with SQLite's online backup API or during a controlled shutdown/checkpoint. Do not copy only the main database file while the app is writing. The database and backups are sensitive because they contain encrypted MTProto session material.

Keep SESSION_ENCRYPTION_KEY outside the repository and separately from database backups. Losing the key makes all stored sessions unrecoverable. Keep a protected recovery copy of the key; do not store it beside the database on the same backup volume.

A restore procedure should preserve the matching encryption key and key ID. A real backup/restore drill must be completed on the target provider before relying on backups.

## Operating notes

- Confirm that outbound Telegram Bot API and MTProto connections are permitted by the selected hosting provider.
- Keep a single persistent process and local SQLite file.
- The initial product is intended for up to five approved regular users, with manual approval by the owner.
- All approved users have the same capabilities. There are no plans, subscriptions, payments or paid feature gates.
- The product does not include CPU, RAM, disk or container resource monitoring, resource alerts or a resource dashboard.
- Provider limits still apply even though TimePulse does not implement its own resource-monitoring feature.
- Keep the database and encryption key backed up separately and securely.
