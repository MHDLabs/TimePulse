# TimePulse

TimePulse is a single-user Cloudflare Worker that updates only your Telegram account's **last name** to the current Tehran time every minute.

Example: `𝟐𝟐:𝟑𝟎`

- 24-hour clock using `Asia/Tehran`
- Mathematical Bold Unicode digits
- Changes only the Telegram last name; first name, username, and bio are untouched
- Uses Telegram MTProto through [mtcute](https://github.com/mtcute/mtcute)
- Skips the profile update when the last name already matches
- No bot token, database, or multi-user service

## Download

The GitHub Release contains one deployment file:

**[`worker.js` — latest release](https://github.com/MHDLabs/TimePulse/releases/latest/download/worker.js)**

Download it to your computer. It is a bundled ES module and includes the runtime dependencies. Do not upload `src/worker.js`; that is the unbundled source file.

## Before deployment

You need:

1. A Cloudflare account with Workers available. A custom domain is not required; the default `workers.dev` address is enough.
2. A Telegram API application from [my.telegram.org/apps](https://my.telegram.org/apps).
3. A Telegram user session string for the account you want TimePulse to update.

**Important:** A Telegram session string grants access to your Telegram account. Treat it like your password. Never send it to anyone, commit it to GitHub, or paste it into a public chat.

## 1. Get Telegram API credentials

1. Open [https://my.telegram.org/apps](https://my.telegram.org/apps).
2. Sign in with the phone number of the Telegram account that TimePulse will update.
3. Create an application if you do not already have one.
4. Save the numeric **API ID** and **API Hash** privately.

Both values will be added to Cloudflare as Secrets later.

## 2. Generate your Telegram Session

Session generation is performed locally on your own computer. Node.js 22 or newer is required.

Open a terminal and run:

```bash
git clone https://github.com/MHDLabs/TimePulse.git
cd TimePulse
npm install
npm run auth
```

Follow the prompts for:

- Telegram API ID
- Telegram API Hash
- Phone number in international format
- Telegram login code
- Two-step verification password, if enabled

At the end, the helper prints a **Session String**. Copy it to a password manager or another private temporary location. You do not need to run `npm run build` for this step.

The Session is for the same Telegram account whose API credentials you used. If you expose it, revoke the session in Telegram under **Settings → Devices**.

## 3. Create the Cloudflare Worker

1. Sign in to the [Cloudflare Dashboard](https://dash.cloudflare.com/).
2. Open **Workers & Pages**.
3. Select **Create application**.
4. Select **Create Worker** (or the equivalent Worker creation option shown in your dashboard).
5. Name it `timepulse` and deploy the starter Worker.
6. Open the newly created Worker and select **Edit Code**.
7. Replace the starter code with the complete contents of the downloaded `worker.js` file.
   - Open `worker.js` in a local text editor.
   - Select and copy the entire file.
   - In the Cloudflare code editor, select all existing code and paste the copied contents.
8. Select **Save and Deploy**.

Do not create a Pages project. TimePulse is a **Worker** because its scheduled handler must run through a Cron Trigger.

## 4. Add the required Secrets

Open your Worker in the Cloudflare Dashboard:

**Settings → Variables and Secrets → Add**

For each item below, choose type **Secret**, enter the exact variable name, and enter its value.

| Secret name | Value |
|---|---|
| `API_ID` | Numeric Telegram API ID |
| `API_HASH` | Telegram API Hash |
| `TELEGRAM_SESSION` | Session String created in step 2 |

Add all three before enabling the Cron Trigger. Do not store these values as plain-text variables.

Optional:

| Secret name | Purpose |
|---|---|
| `CONTROL_TOKEN` | Enables the protected manual `POST /run` endpoint |

If you add `CONTROL_TOKEN`, use a long, random value and keep it private. Without it, manual execution is disabled. Save the Secrets and select **Deploy** to apply the changes.

## 5. Enable the one-minute Cron Trigger

Open your Worker and go to:

**Settings → Triggers → Cron Triggers → Add Cron Trigger**

Enter this exact expression:

```text
* * * * *
```

This means **once every minute**. Save the trigger.

Cloudflare Cron Triggers use **UTC**. TimePulse independently formats the profile name in `Asia/Tehran`, so the displayed time remains Tehran time. Cron changes can take several minutes to propagate; Cloudflare documents propagation of up to 15 minutes. Do not expect the first scheduled invocation immediately after saving.

## 6. Verify the deployment

### Check the Worker endpoint

Open your Worker's `workers.dev` URL with `/health` appended:

```text
https://YOUR-WORKER.YOUR-SUBDOMAIN.workers.dev/health
```

Expected response:

```json
{"ok":true,"service":"TimePulse"}
```

This only checks that the Worker responds. It does not sign in to Telegram.

### Check scheduled execution

In the Cloudflare Dashboard, open:

**Workers & Pages → timepulse → Observability**

Inspect the logs. Successful Telegram runs write one of these events:

- `updated`: the Telegram last name was changed to the current Tehran time.
- `unchanged`: the last name already matched the current Tehran time.
- `flood_wait`: Telegram has temporarily restricted the account action.

The scheduled handler runs every minute, but Cloudflare Cron is a best-effort scheduler, not a real-time clock.

### Optional: run once manually

This is available only when you configured `CONTROL_TOKEN`.

Send a POST request to:

```text
https://YOUR-WORKER.YOUR-SUBDOMAIN.workers.dev/run
```

with this header:

```text
Authorization: Bearer YOUR_CONTROL_TOKEN
```

The endpoint is protected. Do not share the token or put it in a public issue or screenshot.

## Troubleshooting

**The Worker returns `Missing required secret`**

One or more of `API_ID`, `API_HASH`, or `TELEGRAM_SESSION` is missing or empty. Add it under **Settings → Variables and Secrets** as a Secret, then deploy the change.

**`/health` works, but the Telegram name does not change**

Check that the Cron Trigger exists and that its expression is exactly `* * * * *`. Then inspect the Worker's Observability logs. Cron changes may take up to 15 minutes to propagate.

**The logs show `flood_wait`**

Telegram has temporarily restricted profile updates. Stop or remove the Cron Trigger while the restriction is active. Do not keep triggering the same action every minute during a FloodWait. Re-enable the trigger only after the cooldown has passed.

**The Telegram session is invalid or revoked**

Generate a new Session by repeating step 2, then replace the `TELEGRAM_SESSION` Secret in Cloudflare and deploy the change.

## Important limitations

- Telegram does not publish a guaranteed safe rate for changing profile names every minute. This cadence is frequent and may trigger Telegram restrictions. Use it at your own discretion.
- If Telegram returns FloodWait, the current invocation stops. TimePulse does not retry aggressively.
- Cloudflare Cron is not guaranteed to execute at the exact second.
- The Worker imports the session into temporary in-memory storage for each invocation; it does not keep a long-lived Telegram connection.
- Mathematical Bold digits are Unicode characters and may render differently in some Telegram clients.
- TimePulse is an unofficial third-party project and is not affiliated with Telegram or Cloudflare.

## Build from source

The source repository also supports local testing and building:

```bash
npm install
npm test
npm run build
```

The build produces `worker.js` in the repository root. GitHub Releases publish **only** this file as the deployment asset.

## License

MIT. See [LICENSE](LICENSE).
