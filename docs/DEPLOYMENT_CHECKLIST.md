# Bot-Hosting Deployment Checklist

> **Wispbyte status:** The free-tier deployment documented in [WISPBYTE_FREE_HOSTING.md](WISPBYTE_FREE_HOSTING.md) was brought online on 14 December 2026. The owner completed browser-based Telegram sign-in and confirmed that Last Name is active and working. This checklist below is specifically for the separate Bot-Hosting setup; its status must not be confused with the verified Wispbyte instance.

The Python implementation is on the public `main` branch. Use this checklist to verify a Bot-Hosting deployment; until the live checks pass on that provider, that deployment is not production-verified.

## 1. Verify the public repository

Before creating a Bot-Hosting deployment, open the public `main` branch and confirm that it contains at least:

- `main.py` at the repository root;
- `requirements.txt` at the repository root;
- `src/timepulse/` with the application modules;
- `migrations/0001_initial.sql`;
- `.env.example` and the current Python README files.

The deployment wizard clones the selected branch as it exists on GitHub at creation time, so confirm the branch head is the commit you intend to deploy.

## 2. Create the deployment

Use the public GitHub deployment wizard:

`https://bot-hosting.net/deploy?source=github&repo=MHDLabs/TimePulse&branch=main&name=TimePulse`

Select Application, public GitHub repository, branch `main`, and Python 3.11 or newer. Python 3.14.10 ran successfully on Wispbyte, but Bot-Hosting-specific runtime compatibility still needs its own verification. Keep `main.py` as the entry file and enable automatic pull on restart. Ensure `requirements.txt` is installed on startup.

## 3. Configure environment values

Set the following in the host's Environment tab. Mark credentials and encryption material as Secret.

| Name | Required value |
|---|---|
| `BOT_TOKEN` | Token created by BotFather |
| `OWNER_TELEGRAM_ID` | Numeric Telegram ID of the account owner |
| `API_ID` | Numeric API ID from `my.telegram.org/apps` |
| `API_HASH` | 32-character hexadecimal API Hash from Telegram |
| `SESSION_ENCRYPTION_KEY` | URL-safe Base64 of 32 random bytes |
| `SESSION_ENCRYPTION_KEY_ID` | Stable non-secret identifier, e.g. `primary-2026-12` |
| `PUBLIC_BASE_URL` | Exact HTTPS origin activated in Bot-Hosting Domains |

Optional settings:

- `DATABASE_PATH=data/timepulse.sqlite3`
- `AUTH_LINK_TTL=300`
- `AUTH_MAX_ATTEMPTS=5`
- `LOG_LEVEL=INFO`

Bot-Hosting supplies `SERVER_PORT`; do not set it to a guessed port. The app binds to `0.0.0.0` on the provided value.

Generate the encryption key locally, never in a public issue or chat:

```bash
python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

Keep a protected recovery copy of this key separate from the database and every backup. Losing the key makes the stored Telegram sessions unrecoverable.

## 4. Storage and network

- Keep `data/` on the deployment's persistent filesystem.
- Use one application process and one SQLite database file.
- Activate the public HTTPS domain and use that exact origin as `PUBLIC_BASE_URL`.
- Do not use the direct node IP/port as the authentication URL. The Edge domain is the HTTPS endpoint.
- Confirm that the selected plan permits outbound Telegram MTProto connections and provides sufficient memory/storage.

## 5. First-start checks

1. Start the deployment and confirm the console logs `TimePulse started`.
2. Open `https://YOUR-DOMAIN/health`; expect JSON with `status: ok`.
3. Send `/start` to the bot from the configured owner account.
4. Share the owner's own contact with the Telegram contact button.
5. Open the short-lived link and enter the Telegram login code only in the HTTPS browser page.
6. Enter the 2FA password there only if Telegram requests it.
7. Confirm the bot reports a successful connection and `/start` shows the connected account.
8. Enable Last Name from the bot menu and verify the profile changes to Tehran `HH:MM`.
9. Stop the service from the bot and confirm later changes stop.
10. Restart the deployment and confirm the encrypted session restores without asking for a new login.
11. Confirm the service resumes only if it was enabled before restart.

A successful `/health` response proves only that aiohttp is reachable. It does not prove Telegram Bot API, MTProto, persistent storage or the live login flow work.

## 6. Backup and recovery

Create a consistent backup using SQLite's online backup API:

```bash
python tools/backup_database.py --database data/timepulse.sqlite3 --destination backups --keep 7
```

Backups contain encrypted MTProto session material and must be protected. The encryption key must not be stored in the same backup directory. Verify a restore procedure before relying on backups.

Restore is manual: stop the process, replace the database file with the backup, remove stale `-wal` and `-shm` files, restrict permissions to the owner, keep the same `SESSION_ENCRYPTION_KEY` and key ID, then start and verify `/start` and `/status`. This drill has not been performed yet.

## 7. Deployment readiness assessment

Status of the Bot-Hosting path at the last documentation reconciliation (isolated Python 3.12 test environment; no Bot-Hosting access). The Wispbyte live deployment is documented separately above and in WISPBYTE_FREE_HOSTING.md:

| Area | Status | Evidence |
|---|---|---|
| Repository correctness | Partially verified | Implementation and docs are on `main`; lint and format checks do not pass yet and no CI gates them. |
| Unit-test coverage | Partially verified | 34 tests pass (configuration, database, migrations, encryption, client manager, time, regressions). Bot, web-auth, auth-service and scheduler layers have no dedicated tests. |
| Integration-test coverage | Partially verified | Fresh-database migration, reopen, permissions, crypto roundtrip and a mocked full startup with a real local HTTP listener pass. |
| Real Telegram behavior | Not verified | Bot polling, MTProto login, 2FA, profile update, FloodWait, session restore and remote logout have not run against a real account. |
| Hosting configuration | Not verified | Bot-Hosting runtime, `SERVER_PORT` injection, Edge header forwarding, persistent storage and the Python 3.14 runtime have not been exercised. |
| Production deployment | Not verified | No deployment has been created or observed. |

## 8. Go-live gate

Do not consider production readiness complete until all of the following have been demonstrated on the real deployment:

- successful owner-only bot access;
- successful contact validation and MTProto login;
- successful 2FA flow when enabled on the Telegram account;
- correct rejection of a mismatched account identity;
- persistent encrypted session across a process restart;
- correct `Asia/Tehran` minute updates and service stop/start behavior;
- safe behavior during a Telegram `FloodWait` and temporary network loss;
- confirmed remote logout on disconnect;
- a working database backup and restore drill.

If remote logout cannot be confirmed, keep the account in `revocation_pending` and revoke the session manually from Telegram's Devices settings.
