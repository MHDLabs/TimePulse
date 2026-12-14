# Architecture (planned)

> Everything in this document is **planned**. The Python implementation does not exist yet; this describes the intended design that the implementation phase must follow.

## Overview

TimePulse will run as **one Python application** with a coordinated asynchronous (`asyncio`) runtime. A single process hosts three cooperating parts:

```text
                    ┌──────────────────────────────┐
   Owner  ────────► │  Telegram Bot (aiogram)      │  central management interface
                    │  - owner authorization       │
                    │  - onboarding / contact      │
                    │  - service controls/status   │
                    └──────────────┬───────────────┘
                                   │ internal calls
                    ┌──────────────▼───────────────┐
                    │  Core                        │
                    │  - configuration             │
                    │  - service registry          │
                    │  - scheduler / lifecycle     │
                    └───┬──────────────────┬───────┘
                        │                  │
          ┌─────────────▼──────┐  ┌────────▼─────────────────┐
          │ MTProto (Telethon) │  │ Auth HTTP server         │
          │ - login            │  │ (aiohttp, temporary)     │
          │ - profile updates  │  │ - login code / 2FA form  │
          └─────────────┬──────┘  └────────┬─────────────────┘
                        │                  │
                    ┌───▼──────────────────▼───┐
                    │ SQLite                   │
                    │ - encrypted session      │
                    │ - service state/config   │
                    │ - auth challenges (hash) │
                    └──────────────────────────┘
```

## Components

| Component | Planned technology | Responsibility |
| --- | --- | --- |
| Telegram Bot | aiogram | The only permanent user interface. Long polling; owner authorization; onboarding; service status and controls. |
| MTProto client | Telethon | Account login and account operations (initially Last Name updates). Persistent connection with reconnect and `FloodWait` handling. |
| Auth HTTP server | aiohttp | Temporary HTTPS login page for entering the login code and, if required, the two-step verification password. Not a dashboard. |
| Database | SQLite | Encrypted session, service configuration/state, hashed authentication challenges. |
| Session encryption | `cryptography` | Encrypt session data at rest; key from the environment. |
| Runtime | `asyncio` | One event loop coordinating bot, MTProto client, HTTP server, and service scheduling. |
| Tests | pytest | Unit and integration tests for the implementation phase. |

## Design rules

- **Bot-first:** all management happens in Telegram. The browser page exists only for the minutes-long login operation and exposes nothing else.
- **Single process, single public port:** the auth endpoint shares the application and the platform-provided port; no separate web service.
- **Service registry:** account utilities register as services with clear boundaries (configuration, start/stop, status) so future services reuse the same bot interface, authentication, and storage instead of forking the app.
- **Modular boundaries:** bot handlers, authentication, storage, and services are separate modules with narrow interfaces; services do not reach into bot or HTTP internals.
- **Fail closed:** missing configuration, identity mismatch, expired challenges, or decryption failure stop processing rather than degrading into an unauthenticated state.
- **No unnecessary updates:** services compare desired vs. current state before calling Telegram, and respect `FloodWait` exactly.

## Data flow for the first service

1. The scheduler computes the current Tehran time (`Asia/Tehran`, 24-hour, ASCII digits).
2. If it differs from the last applied Last Name value, the service asks the MTProto client to update the profile.
3. The result (success, `FloodWait`, network error) is recorded and reflected in the bot's status view.

See [AUTHENTICATION.md](AUTHENTICATION.md), [HOSTING.md](HOSTING.md), [DEVELOPMENT.md](DEVELOPMENT.md), and [../SECURITY.md](../SECURITY.md).
