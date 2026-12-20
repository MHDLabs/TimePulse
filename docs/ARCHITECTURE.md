# Architecture

## Runtime contract

TimePulse is one Python process with one asyncio event loop and one persistent local SQLite database. The process owns the Telegram bot, the temporary HTTPS authentication endpoint, Telethon clients and the scheduler.

The target product is intentionally small: one owner manually approves up to five regular users. Every approved user gets the same profile automation features. There are no plans, subscriptions, payments, resource monitoring or advanced administration services.

```text
Telegram Bot API
      ^
      | outbound long polling
    aiogram
      |
Application services / access policy
      |-------------------------------|
      |                               |
 User access                    Profile Engine
 approval                       desired profile
      |                               |
      |                           Scheduler
      |                               |
      |                        Telegram Manager
      |                               |
      |                            Telethon
      |                               |
      |                         Telegram MTProto
      |
 Repositories / aiosqlite / SQLite
```

The bot is the only permanent management interface. The browser page exists only for the short-lived Telegram sign-in flow; it is not a user dashboard.

## Main responsibilities

| Component | Responsibility |
|---|---|
| Bot | Private-chat user interface, /start, user settings and the small owner approval interface. |
| Access policy | Pending, approved and blocked access states; owner-only decisions; five-user capacity check. |
| Authentication | User-owned login flow, one-time tokens, code/2FA processing and Telegram identity verification. |
| Telegram client manager | Own, restore and close encrypted Telethon sessions. |
| Profile engine | Compose the final desired name and Bio from enabled features and apply only necessary changes. |
| Scheduler | Run daily jobs and Bio Clock refreshes without one loop per automation. |
| Restore manager | Keep original values and safely restore only values still owned by TimePulse. |
| User reports | Store and show each user their own recent operations and errors. |
| Database | SQLite connection, migrations, transactions and owner-scoped persistence. |

There is no resource-monitoring component. Do not add CPU, RAM, disk, host/container metrics, resource alerts or a monitoring dashboard to this product scope.

## Access and approval flow

1. A person sends /start to the bot in a private chat.
2. The application creates or resolves that person's user record in the pending state.
3. The bot notifies the configured owner and shows approve/reject actions.
4. Only the configured owner can approve or reject a request. The owner identity is checked again inside each callback.
5. Approval succeeds only when fewer than five regular users are already approved.
6. If capacity is full, the request remains pending and the bot tells the owner that no slot is available.
7. Once approved, the user can share their own Telegram contact and start the HTTPS sign-in flow.
8. A blocked or pending user cannot connect accounts, start automations or read user data.

The owner is a separate administrator and does not occupy one of the five regular-user slots. Pending and blocked users do not occupy a slot. Revoking a user's access frees the slot.

Keep this state separate from account/session lifecycle status. A user's access can be blocked while their encrypted Telegram session remains stored for possible future re-approval.

## Profile engine

All automations that affect the Telegram profile must go through one Profile Engine. Individual features produce desired values; they must not independently overwrite Telegram fields.

The engine combines:
- Daily Name output;
- Daily Bio text;
- Bio Clock output;
- the selected theme and formatting.

The engine compares the composed result with the current profile and sends an update only when a value differs. Profile updates are serialized per Telegram account. Multiple due features affecting the same field are resolved in one composition step and, where possible, one Telegram update.

The original profile snapshot is captured before the first automated change. Restore compares the current field with the last value applied by TimePulse and restores only if they still match. If the user manually changed the field afterward, Restore leaves it untouched and reports that it was skipped.

## Modules

| Module | Responsibility |
|---|---|
| config.py | Load and validate environment configuration once. |
| app.py | Compose components, start services and shut down in order. |
| bot.py | aiogram handlers, private-chat registration, approval controls and user UI. |
| auth_service.py | In-memory login state, one-time tokens, code/2FA processing and requester-bound identity checks. |
| web_auth.py | aiohttp authentication routes, HTTPS/Host/Origin checks, browser page and secure cookie. |
| telegram_client.py | Restore, own and close persistent Telethon clients. |
| security.py | AES-256-GCM session envelope and token hashing. |
| database.py | SQLite connection, migrations, atomic access approval and owner-scoped persistence. |
| profile_engine.py | Compose and apply the desired profile state. Target module; implement when profile automation work begins. |
| scheduler.py | Coordinate daily and clock work without creating a loop per automation. |
| restore.py | Capture and safely restore profile values. Target module. |
| reports.py | User-scoped operation history and error summaries. Target module. |
| time_utils.py | IANA timezone handling, daily schedule calculations and clock formatting. |

## Dependency rules

- Bot handlers call application/database methods; they do not issue SQL directly or construct Telethon clients.
- Approval/rejection callbacks re-check the configured owner's identity and role before calling the access policy.
- Every user feature and account operation checks that the sender is approved.
- HTTP handlers call AuthenticationService; they do not query the database directly.
- Authentication owns temporary login clients until the account is verified and promoted to active.
- TelegramClientManager owns long-lived Telethon client lifetimes. Account-level locks serialize profile updates and logout operations.
- Profile features do not call Telethon directly. They submit desired values to Profile Engine.
- Service implementations do not depend on aiogram or aiohttp.
- SQL and SQLite details stay inside database.py.
- Service implementations are registered in Python code. Database rows contain configuration and state, never executable plugin code.

## Startup sequence

1. Validate required environment values. Startup fails closed on missing or malformed secrets.
2. Open the persistent SQLite file, enable foreign keys/WAL and apply pending migrations.
3. Cancel unfinished browser challenges and remove unauthenticated pending-account rows. Authenticated-but-unverified sessions remain encrypted with revocation_pending status for safe cleanup.
4. Bootstrap the configured owner.
5. Restore only eligible, verified Telegram sessions. A user's access state must be approved before that user can access account or automation features.
6. Start the temporary HTTPS authentication listener on 0.0.0.0 and the configured server port.
7. Start the scheduler and bot polling.

## Shutdown sequence

Stop the scheduler, stop the HTTP listener, clean up in-memory authentication flows, disconnect active and revocation-only Telethon clients without treating a disconnect as remote logout, close the bot HTTP session, checkpoint SQLite WAL and close the database. Normal process shutdown must not revoke a verified active Telegram session.

## Scheduler behavior

The scheduler stores due times and resumes work after restart. Daily Name and Daily Bio use each user's IANA timezone. Bio Clock uses a conservative configurable interval and must not send an update when the rendered value has not changed.

FloodWait must schedule a cooldown for the affected account/operation and must not block bot polling or other users. A transient connection failure is retried according to a bounded policy. Unauthorized sessions or identity mismatches pause affected automation and require user re-authentication.

## Persistence and scaling boundary

SQLite is appropriate for the initial single-process, five-user deployment. Do not mount the same SQLite file into multiple replicas. Horizontal scaling and PostgreSQL migration are outside the initial product scope.
