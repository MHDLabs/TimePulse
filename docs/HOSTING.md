# Hosting Guide

## Verified deployment: Wispbyte free Python hosting

A live Wispbyte free-tier deployment was completed on 14 December 2026. The deployed bot completed owner authentication through the HTTPS browser flow, and the Last Name service was enabled and confirmed working.

For the exact Wispbyte panel setup, private `timepulse.env` format, persistent encryption-key handling, automatic-pull Startup Command, port/subdomain requirements and observed troubleshooting steps, use [Wispbyte Free Hosting](WISPBYTE_FREE_HOSTING.md).

This is evidence for the recorded Wispbyte instance only. It does not imply that another Wispbyte node, another plan or another hosting provider has identical routing or runtime behavior.

## Alternative target: Bot-Hosting

The remaining sections describe the separate Bot-Hosting Python application runtime and public GitHub deployment flow.

- [Create a deployment](https://bot-hosting.net/docs/guides/create-a-deployment)
- [Deploy from GitHub](https://bot-hosting.net/docs/guides/clone-a-github-repository)
- [Set up a deployment](https://bot-hosting.net/docs/guides/set-up-a-deployment)
- [Network and ports](https://bot-hosting.net/docs/deployments/network-and-ports)

Re-check plan limits and current platform behavior before the actual deployment; platform plans and runtime versions can change.

## Deployment wizard

1. Choose **Application**.
2. Choose **GitHub**, then enter the public repository URL `https://github.com/MHDLabs/TimePulse`.
3. Select branch `main` and enable auto-pull at restart.
4. Select Python 3.11 or newer. Python 3.14.10 was used successfully on the separate Wispbyte deployment; Bot-Hosting-specific compatibility must still be verified there.
5. Use `main.py` as the entry file. Bot-Hosting's Python startup flow installs from `requirements.txt`.
6. Add the required environment values as platform environment variables; mark secrets as Secret.
7. Activate a public HTTPS domain.
8. Set `PUBLIC_BASE_URL` to the exact origin of that domain.
9. Keep `data/` on persistent deployment storage.
10. Start and inspect console output.

The current Bot-Hosting documentation also supports a prefilled public-repository deployment URL:

`https://bot-hosting.net/deploy?source=github&repo=MHDLabs/TimePulse&branch=main&name=TimePulse`

## Process and network

One Python process runs aiogram long polling, Telethon clients, aiohttp, the scheduler and SQLite. Long polling is outbound and does not need an inbound webhook port.

The application reads `SERVER_PORT` and binds aiohttp to `0.0.0.0`. Do not hard-code the port or bind only to `127.0.0.1`.

## HTTPS edge

The public browser connects over HTTPS to the Bot-Hosting Edge. Edge terminates TLS and forwards the request to the application. The app does not install a second TLS listener on that primary port.

The application expects Bot-Hosting Edge to forward the standard `Host` and `X-Forwarded-Proto: https` headers for public-domain requests; verify this on the real deployment. The primary node port can also be reached directly without TLS, and the application cannot distinguish a spoofed forwarded header on that port, so never use or share that address for browser login and keep the canonical HTTPS domain as the only advertised authentication URL. The unauthenticated `/health` endpoint answers on both paths and proves only that aiohttp is reachable.

The browser flow requires:

- canonical `PUBLIC_BASE_URL` beginning with `https://`;
- exact Host validation;
- `X-Forwarded-Proto: https`;
- matching Origin for browser POST requests;
- cookie scope limited to a host-only `__Host-` cookie;
- no login secrets in URL query strings, request paths or logs.

Do not expose the direct node address as the authentication URL; it is not protected by Edge TLS.

## Environment

Set the values listed in [README.md](../README.md#environment-variables) or [README-fa.md](../README-fa.md#متغیرهای-محیطی). `SERVER_PORT` is provided by the platform. The deployment must have:

- bot token;
- owner Telegram numeric ID;
- Telegram API ID and API Hash;
- 32-byte Base64 session encryption key and key ID;
- canonical HTTPS public base URL;
- persistent local storage for the SQLite database.

## Persistence and recovery

Keep `data/timepulse.sqlite3` on the deployment's persistent filesystem. SQLite may also create `-wal` and `-shm` files while it is active.

Create consistent backups with SQLite's online backup API or during a controlled shutdown/checkpoint. Do not copy only the main database file while the app is writing. The database and backups are sensitive because they contain encrypted MTProto session material.

Keep `SESSION_ENCRYPTION_KEY` outside the repository and separately from database backups. Losing the key makes all stored sessions unrecoverable. Keep a protected recovery copy of the key; do not store it beside the database on the same backup volume.

## Limits and operating notes

- Use one application process and one SQLite file.
- Do not scale this deployment horizontally while it uses SQLite.
- Monitor memory and Telethon connection stability on the selected plan.
- Confirm that outbound MTProto connections are permitted by the selected hosting plan and platform rules.
- If a free plan has periodic renewal requirements, follow the current billing panel instructions.
