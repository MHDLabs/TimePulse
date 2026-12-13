# TimePulse

A tiny single-user Cloudflare Worker that updates only your Telegram account's **last name** to the current Tehran time every minute.

Example: `𝟐𝟐:𝟑𝟎`

- JavaScript, Cloudflare Workers, Cron Trigger (`* * * * *`)
- Telegram MTProto through [mtcute](https://github.com/mtcute/mtcute)
- 24-hour clock, `Asia/Tehran`, mathematical bold digits
- Never changes first name, username, or bio
- Skips the Telegram request when the last name already matches
- No dashboard, database, bot token, or multi-user features

> **Important:** This project uses a Telegram user session. The session string grants account access and must be treated like a password. Never commit it or share it. Revoke the session from Telegram **Settings → Devices** if it is exposed.

## How it works

1. A one-time local Node.js helper signs in to your Telegram account and exports an mtcute session string.
2. Build the single-file Worker bundle with `npm run build`.
3. Add `API_ID`, `API_HASH`, and `TELEGRAM_SESSION` as Cloudflare Worker secrets.
4. Upload the generated `worker.js` in the Cloudflare dashboard.
5. Add the Cron Trigger `* * * * *`.

Each scheduled invocation creates an in-memory MTProto client, imports the saved session, reads the current profile, changes only `last_name` when needed, and disconnects.

## Requirements

- A Telegram API application from https://my.telegram.org/apps
- Node.js 22 or newer for local session setup and bundling
- A Cloudflare Workers account with Cron Triggers enabled
- A compatible Cloudflare Workers runtime with outbound WebSocket support

## 1. Get Telegram API credentials

Create an application at https://my.telegram.org/apps and keep its API ID and API Hash private.

## 2. Create the Telegram session locally

```bash
npm install
npm run auth
```

Follow the prompts for phone number, login code, and (if enabled) 2-step verification password. The helper prints one session string. Copy it directly into a password manager temporarily; do not paste it into source files.

The helper uses a separate local Node.js client only for the initial interactive sign-in. The exported session is imported by the Worker at runtime.

## 3. Build the release bundle

```bash
npm run build
```

The output is **`worker.js`** in the repository root. It is a bundled ES module intended for manual upload to Cloudflare Workers. The bundle contains the application and its pinned npm dependencies; do not upload `src/worker.js` instead.

## 4. Configure Cloudflare

Create a Worker and upload the generated `worker.js` using the dashboard's code editor/upload workflow.

Add these as **Worker Secrets**, not plaintext variables:

| Secret | Value |
|---|---|
| `API_ID` | Numeric API ID from my.telegram.org |
| `API_HASH` | API Hash from my.telegram.org |
| `TELEGRAM_SESSION` | Session string printed by `npm run auth` |

Then add this Cron Trigger:

```text
* * * * *
```

Cron expressions are evaluated in UTC. This does not affect the displayed clock: the Worker explicitly formats time in `Asia/Tehran`.

The Worker exposes:
- `GET /health`: basic health response; does not contact Telegram.
- `POST /run`: manual run, protected by the `CONTROL_TOKEN` secret. Send `Authorization: Bearer <CONTROL_TOKEN>`.

To enable manual runs, create a random high-entropy `CONTROL_TOKEN` Worker Secret. If it is not configured, manual runs are disabled. Do not expose this token.

## 5. Verify

Use Cloudflare **Logs** to inspect scheduled executions. A successful run logs one of:
- `updated` — Telegram last name changed.
- `unchanged` — already displaying the current Tehran time.

A run can be delayed by Cloudflare scheduling or Telegram network conditions. Every-minute Cron is not a guarantee of execution at the exact second.

## Release downloads

Tag a version (for example `v1.0.0`) and publish a GitHub Release. The release workflow builds and attaches `worker.js` as a release asset. Download that asset for manual dashboard deployment.

## Limitations and safety

- Telegram may apply FloodWait or other account/API restrictions. TimePulse respects FloodWait and does not retry aggressively.
- A one-minute profile update cadence is relatively frequent. Telegram does not publish a guaranteed safe update rate; use at your own discretion.
- If Telegram returns FloodWait, the current invocation stops. Check logs before continuing; repeated scheduled attempts can encounter the same restriction.
- Mathematical bold digits are Unicode characters. Telegram may display them differently across clients.
- Cloudflare Cron is best-effort scheduling, not a real-time clock.
- The Worker uses in-memory storage for one invocation and imports the session string each time. It does not keep a long-lived Telegram connection.
- This is an unofficial third-party project and is not affiliated with Telegram or Cloudflare.

## Development

```bash
npm test
npm run build
```

See [README-fa.md](README-fa.md) for Persian documentation.

## License

MIT. See [LICENSE](LICENSE).
