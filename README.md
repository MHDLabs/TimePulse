# TimePulse

> TimePulse is a Python-based Telegram account utility platform, starting with automated Tehran-time profile updates and designed to support additional account services through a single Telegram bot.

[Persian README](README-fa.md) · [Roadmap](ROADMAP.md) · [Architecture](docs/ARCHITECTURE.md) · [Authentication](docs/AUTHENTICATION.md) · [Hosting](docs/HOSTING.md) · [Security](SECURITY.md)

## Status

**Repository foundation / pre-implementation.** TimePulse is being rebuilt in Python. The legacy JavaScript/Cloudflare Worker implementation has been removed from the working tree (its history remains in Git), and the Python application has **not** been implemented yet. Nothing in this README should be read as a claim that the planned bot, authentication flow, or profile service is already working or deployable.

## Why Python?

The previous implementation ran as a JavaScript Cloudflare Worker. The new direction is a single, long-running Python application because the planned product needs:

- a persistent MTProto client connection (Telethon) rather than short-lived request handlers;
- a Telegram bot as the central management interface (aiogram);
- a small, temporary HTTPS endpoint used only during login;
- local, persistent SQLite storage for encrypted session data and service state;
- one coordinated `asyncio` runtime that is simple to host, inspect, and maintain.

## How it will work

1. The owner starts the Telegram bot. The bot checks the Telegram user ID against the configured authorized owner.
2. The owner shares their own phone number with Telegram's contact-sharing button; the bot verifies the shared contact belongs to the sender.
3. The bot requests a Telegram login code through MTProto (Telethon). Telegram itself chooses how that code is delivered — it is not always SMS.
4. The bot sends a cryptographically random, single-use, short-lived HTTPS authentication link. The owner enters the login code (and the two-step verification password, if Telegram asks for one) on that temporary page — never in the Telegram chat.
5. After login, the authenticated account's identity is checked against the authorized owner. Only then is the session encrypted and stored.
6. The owner manages services from the Telegram bot interface. There is no permanent web dashboard.

See [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md) for the full intended flow and its security requirements.

## First service: Tehran-time Last Name

The first planned service keeps the account's Telegram **Last Name** synchronized with the current time in Tehran (`Asia/Tehran`), in 24-hour format with standard ASCII digits. The service should avoid unnecessary profile updates, respect Telegram `FloodWait` limits exactly, and expose its status and controls inside the bot.

## Extensibility

TimePulse is planned as a small platform, not a one-off script: a service registry will let additional account utilities (for example profile/Bio utilities and other account-customization helpers) plug into the same bot interface, authentication, and storage. Future services are **planned only**; see [ROADMAP.md](ROADMAP.md).

## Planned technology stack

| Area | Planned choice |
| --- | --- |
| Language / runtime | Python, `asyncio` |
| Telegram Bot | aiogram (long polling) |
| Telegram MTProto | Telethon |
| Temporary auth HTTP server | aiohttp |
| Database | SQLite |
| Session encryption | `cryptography` |
| Tests | pytest |

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Planned hosting

The selected deployment target is the Bot-Hosting Python Telegram bot template:
<https://bot-hosting.net/dash/templates/view/telegram-bot-starter-python>

One Python process will run the bot (long polling), the MTProto client, and the temporary authentication endpoint on the single public port provided by the platform, with persistent storage for the SQLite database. See [docs/HOSTING.md](docs/HOSTING.md) and [BH_README.md](BH_README.md). The application is not deployable yet because the Python implementation does not exist.

## Security principles

- An MTProto session is a sensitive, account-level credential — not a limited "profile editing" permission. It is encrypted at rest and never committed to Git or published in artifacts.
- Login codes and two-step verification passwords are entered only on the temporary HTTPS page, never sent in Telegram chat, never placed in URL query parameters, and never logged or persisted raw.
- Authentication links are single-use, short-lived, rate-limited, bound to the authorized owner, and stored only as a hash. Authentication fails closed.
- Secrets come from environment variables / the hosting platform's secret management, never from the repository.

Full policy: [SECURITY.md](SECURITY.md).

## Roadmap

Development is organized in six phases, from repository foundation to future services. No dates are promised. See [ROADMAP.md](ROADMAP.md).

## License

MIT — see [LICENSE](LICENSE).
