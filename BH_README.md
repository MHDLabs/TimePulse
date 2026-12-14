# ⏰ TimePulse on Bot-Hosting

TimePulse is packaged for the Bot-Hosting Python Application runtime. Use the public repository source so the deployment can pull updates from `main`.

**Direct deployment link:**

`https://bot-hosting.net/deploy?source=github&repo=MHDLabs/TimePulse&branch=main&name=TimePulse`

## Deployment choices

- Type: Application
- Source: GitHub
- Repository: `MHDLabs/TimePulse`
- Branch: `main`
- Python: 3.14 (or 3.11+; the 3.14 runtime is not verified yet)
- Entry file: `main.py`
- Dependencies: `requirements.txt`
- Auto-pull at restart: enabled

## Environment secrets

Set these in the deployment's Environment panel. Mark credential values as Secret.

```env
BOT_TOKEN=
OWNER_TELEGRAM_ID=
API_ID=
API_HASH=
SESSION_ENCRYPTION_KEY=
SESSION_ENCRYPTION_KEY_ID=primary-2026-12
PUBLIC_BASE_URL=https://your-deployment-domain
DATABASE_PATH=data/timepulse.sqlite3
AUTH_LINK_TTL=300
AUTH_MAX_ATTEMPTS=5
LOG_LEVEL=INFO
```

The platform supplies `SERVER_PORT`; do not set a hard-coded port. For local testing, `.env.example` shows a development default.

Generate the encryption key with:

```bash
python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

## Network

The process binds aiohttp to `0.0.0.0:$SERVER_PORT`. Telegram bot updates use outbound long polling. The public HTTP surface is the temporary `/auth` flow plus unauthenticated `/` and `/health` liveness responses. The health response proves only that aiohttp is reachable.

Activate the deployment's public HTTPS domain, then set `PUBLIC_BASE_URL` to its exact HTTPS origin. The platform Edge terminates TLS and forwards HTTP to the application. The application requires the expected Host, `X-Forwarded-Proto: https` and same-origin Origin header for browser authentication. Do not share or use the direct node address for login.

## Persistent files

Keep `data/timepulse.sqlite3` and its SQLite WAL files on persistent storage. The database contains encrypted MTProto session material. Backups remain sensitive. Keep `SESSION_ENCRYPTION_KEY` outside the repository and separate from every database backup.

Create a consistent backup with:

```bash
python tools/backup_database.py --database data/timepulse.sqlite3 --destination backups --keep 7
```

## First start

1. Confirm all required environment values are present.
2. Start the deployment and inspect Console output.
3. Open the bot and send `/start` from the configured owner account.
4. Share your own contact using the bot's contact button.
5. Open the short-lived link the bot sends, then complete the login code and, if requested, 2FA only in that public HTTPS browser page. The whole flow must finish within `AUTH_LINK_TTL` seconds of the link being created.
6. Return to the bot and enable the Last Name service.
7. Restart the deployment and verify that the encrypted session is restored and the service resumes if it was enabled before the restart.

The service is initially disabled. Version 1 supports one owner and one connected Telegram account. Public multi-user registration is not enabled.

## Operational limits

Use one application process per SQLite file. Do not run multiple replicas against the same SQLite database. Verify the selected plan's persistent storage, memory limits, outbound MTProto allowance, public domain and free-plan renewal requirements before relying on the deployment.
