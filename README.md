# TimePulse

TimePulse is a single-user Cloudflare Worker that updates only your Telegram account's **last name** to the current Tehran time every minute.

Example: `22:30`

- 24-hour clock using `Asia/Tehran`
- Standard ASCII digits (`0–9`) for consistent rendering across Telegram clients
- Changes only the Telegram last name; first name, username, and bio are untouched
- Uses Telegram MTProto through [mtcute](https://github.com/mtcute/mtcute)
- Skips the profile update when the last name already matches
- No bot token, database, or multi-user service

## Release download

Each published GitHub Release contains one deployment file:

- **`worker.js`** — a self-contained Worker script with all JavaScript dependencies and the mtcute WebAssembly module embedded inside it.

Open the [GitHub Releases page](https://github.com/MHDLabs/TimePulse/releases), select the version you intend to deploy, and download its `worker.js` asset. Do not upload `src/worker.js`; that is the unbundled source file. The `latest` download shortcut is intended for a stable release and may not resolve while the newest releases are marked as pre-releases.

## 1. Create your Telegram API application

1. Open the official [Telegram API applications page](https://my.telegram.org/apps).
2. Sign in with the phone number of the Telegram account that TimePulse will update.
3. Create an application if you do not already have one.
4. Save the numeric **API ID** and **API Hash** privately.

Telegram warns that an API Hash cannot be revoked. Keep it private.

## 2. Create and deploy the Cloudflare Worker

1. Sign in to the [Cloudflare Dashboard](https://dash.cloudflare.com/).
2. Open **Workers & Pages** and create a **Worker** (not a Pages project).
3. Name it `timepulse` and deploy the starter Worker.
4. Open **Edit Code**.
5. Replace the starter code with the complete contents of the downloaded `worker.js`.
6. Select **Save and Deploy**.

The release file is self-contained: all JavaScript dependencies and the mtcute WebAssembly binary are embedded in `worker.js`. No extra file, binding, Resource, Wrangler configuration, or dependency installation is required.

A custom domain is not required; the default `workers.dev` address is enough.

## 3. Add API credentials as Secrets

Open your Worker and go to:

**Settings → Variables and Secrets → Add**

Create these two items using type **Secret**:

| Exact variable name | Value |
|---|---|
| `API_ID` | Numeric Telegram API ID |
| `API_HASH` | Telegram API Hash |

Deploy the changes, then open the Worker's root URL again.

### Guided setup page

If either value is missing, the Worker homepage shows the exact missing variable name, a copy button, and instructions linking to the official Telegram API page.

After both values are present and have valid formats, the page displays the Telegram phone-number form. Telegram performs the final API credential check when the code is requested.

## 4. Sign in and generate TELEGRAM_SESSION

On the Worker's root page:

1. Enter your phone number in international format.
2. Select **Send login code**.
3. Enter the code Telegram sends to your account.
4. If Two-Step Verification is enabled, enter its password.
5. TimePulse generates and displays the compatible Session String.

The generated value is for the exact secret name:

`TELEGRAM_SESSION`

Copy the value. In Cloudflare, open **Settings → Variables and Secrets → Add → Secret**, create `TELEGRAM_SESSION`, paste the value, and Deploy.

Refresh the Worker's root page. When the API credentials have valid formats and `TELEGRAM_SESSION` is present, the page displays **TIMEPULSE / CONFIGURED**. This is a local configuration check only: the homepage does not open a Telegram connection or verify the Session on every page view. The actual Telegram authentication is checked when a scheduled Cron run or the optional manual `POST /run` is executed.

### How the login flow handles credentials

- The login process runs inside the Worker over a same-origin WebSocket connection.
- The Telegram phone number, login code, and Two-Step Verification password are processed in temporary memory for that login connection.
- TimePulse does not write those values or the generated Session to a database or application logs.
- The Session String is returned to the browser once so you can manually save it as a Cloudflare Secret.
- The API Hash is never sent to the browser.
- The setup page and `/auth` WebSocket do not currently authenticate Worker ownership. The same-origin `Origin` check is not owner authentication. Anyone who can reach the Worker URL may access the setup flow, so keep the URL private. Access-control changes are intentionally not part of this update.

Do not close the page during login. If the connection drops, start the login flow again. If Telegram is unreachable from Cloudflare, a VPN on your local computer will not change the Worker's outbound network route.

**Security warning:** A Session String grants access to your Telegram account. Treat it like your password. Never send it to anyone, commit it to GitHub, or paste it into a public chat. If it is exposed, revoke the TimePulse session under Telegram **Settings → Devices**.

## 5. Enable the one-minute Cron Trigger

Open the Worker and go to:

**Settings → Triggers → Cron Triggers → Add Cron Trigger**

Enter this exact expression:

```text
* * * * *
```

This means **once every minute**. Save the trigger.

Cloudflare Cron uses UTC. TimePulse independently formats the profile name in `Asia/Tehran`, so the displayed time remains Tehran time. Cron changes can take several minutes to propagate; Cloudflare documents propagation of up to 15 minutes.

## 6. Verify TimePulse

Open the Worker's root URL. **TIMEPULSE / CONFIGURED** means the required Secrets are present and their basic formats are valid. To keep page loads lightweight, the homepage does not connect to Telegram or prove that the Session is still active.

The `/health` endpoint reports configuration and embedded-WASM readiness; it does not perform a Telegram login check. Actual Session validity is exercised by the next scheduled run or by the optional authenticated `POST /run` endpoint. Check Cloudflare Observability for the result.

The monitoring endpoint is:

```text
https://YOUR-WORKER.YOUR-SUBDOMAIN.workers.dev/health
```

It returns a small JSON status response.

In the Cloudflare Dashboard, open:

**Workers & Pages → timepulse → Observability**

Successful scheduled runs write one of these events:

- `updated`: the Telegram last name was changed to the current Tehran time.
- `unchanged`: the last name already matched the current Tehran time.
- `flood_wait`: Telegram has temporarily restricted the account action.

### Optional: run once manually

The manual `POST /run` endpoint is available only if you configured the optional `CONTROL_TOKEN` Secret.

Send a POST request to:

```text
https://YOUR-WORKER.YOUR-SUBDOMAIN.workers.dev/run
```

with this header:

```text
Authorization: Bearer YOUR_CONTROL_TOKEN
```

Keep the token private.

## Troubleshooting

**The homepage says `API_ID` or `API_HASH` is missing**

Add the exact variable name as a Cloudflare Secret under **Settings → Variables and Secrets**, then Deploy and refresh the homepage.

**Telegram rejects the API credentials**

Recheck both values at [my.telegram.org/apps](https://my.telegram.org/apps). The API ID must be a positive number and the API Hash must be 32 hexadecimal characters. Replace the Secrets in Cloudflare and Deploy again.

**The login code does not arrive**

Check Telegram's active sessions and messages, and use the resend-code option only when Telegram allows it. Telegram may deliver the code in another active Telegram session rather than by SMS.

**The login flow reports an internal WASM initialization error**

Download `worker.js` again from the latest Release and replace the entire script in **Edit Code**. The release is self-contained and does not need a separate WASM file.

**The login flow disconnects**

The flow keeps its temporary authorization state in memory while the WebSocket is open. Refresh the page and start again; no partial Session is saved.

**A scheduled run reports an invalid Session**

The Session may have been revoked, expired, or copied incorrectly. Generate a new Session through the setup page, replace the `TELEGRAM_SESSION` Secret, Deploy, and inspect the next scheduled run. The homepage intentionally does not perform this live check.

**A scheduled run cannot reach Telegram**

Cloudflare may temporarily be unable to reach Telegram. Inspect Cloudflare Observability and try again after the network issue clears. A local VPN on your computer does not change Cloudflare's server-side network route.

**The name does not change every minute**

Check that the Cron Trigger exists and that its expression is exactly `* * * * *`. Cron changes may take up to 15 minutes to propagate. Then inspect Observability logs.

**The logs show `flood_wait`**

Telegram has temporarily restricted profile updates. Stop or remove the Cron Trigger while the restriction is active. Do not keep triggering the same action every minute during a FloodWait. Re-enable the trigger only after the cooldown has passed.

## Important limitations

- Telegram does not publish a guaranteed safe rate for changing profile names every minute. This cadence is frequent and may trigger Telegram restrictions. Use it at your own discretion.
- If Telegram returns FloodWait, the current invocation stops. TimePulse does not retry aggressively.
- Cloudflare Cron is not guaranteed to execute at the exact second.
- The Worker imports the Session into temporary in-memory storage for each invocation; it does not keep a long-lived Telegram connection.
- TimePulse uses ordinary ASCII digits (`0–9`), rather than decorative Unicode digits, for cross-client readability.
- TimePulse is an unofficial third-party project and is not affiliated with Telegram or Cloudflare.

## Build from source

The source repository supports local testing and building:

```bash
npm ci
npm test
npm run build
```

Use Node.js 22 or newer and the committed dependency lockfile. The build produces one self-contained `worker.js` file. GitHub Releases publish only this deployment asset. Use `npm ci` rather than `npm install` for reproducible installs from the lockfile.

## License

MIT. See [LICENSE](LICENSE).
