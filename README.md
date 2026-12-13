# TimePulse

TimePulse is a single-user Cloudflare Worker that updates only your Telegram account's **last name** to the current Tehran time every minute.

Example: `𝟐𝟐:𝟑𝟎`

- 24-hour clock using `Asia/Tehran`
- Mathematical Bold Unicode digits
- Changes only the Telegram last name; first name, username, and bio are untouched
- Uses Telegram MTProto through [mtcute](https://github.com/mtcute/mtcute)
- Skips the profile update when the last name already matches
- No bot token, database, or multi-user service

## Release download

The GitHub Release contains two deployment files:

- **[`worker.js`](https://github.com/MHDLabs/TimePulse/releases/latest/download/worker.js)** — the Worker script.
- **[`mtcute-simd.wasm`](https://github.com/MHDLabs/TimePulse/releases/latest/download/mtcute-simd.wasm)** — the WebAssembly module required by mtcute.

Download both files. Do not upload `src/worker.js`; that is the unbundled source file.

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
6. Open **Resources** in the editor.
7. Add a **WebAssembly** Resource named exactly `MTCUTE_WASM` and upload the release file `mtcute-simd.wasm`.
8. Select **Save and Deploy**.

`MTCUTE_WASM` is a WebAssembly Resource, not a Secret or a text variable. TimePulse passes this precompiled module directly to mtcute instead of fetching it from a `file://` URL.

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

Refresh the Worker's root page. TimePulse checks the stored Session against Telegram. When the connection is valid, the page changes to a minimal **TIMEPULSE / HEALTHY** status.

### How the login flow handles credentials

- The login process runs inside the Worker over a same-origin WebSocket connection.
- The Telegram phone number, login code, and Two-Step Verification password are processed in temporary memory for that login connection.
- TimePulse does not write those values or the generated Session to a database or application logs.
- The Session String is returned to the browser once so you can manually save it as a Cloudflare Secret.
- The API Hash is never sent to the browser.
- Keep the setup URL private until the Session has been configured. The setup page is intended for the Worker owner, not for public sharing.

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

Open the Worker's root URL. If the API credentials and Telegram Session are valid, it shows:

**TIMEPULSE / HEALTHY**

The page verifies the Telegram Session by connecting and reading the current account. It does not expose your account details.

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

**The homepage says the mtcute WASM Resource is missing**

Open **Edit Code → Resources** and add a WebAssembly Resource named exactly `MTCUTE_WASM`. Upload `mtcute-simd.wasm` from the same Release, then Save and Deploy. The file is not a Secret or a text variable.

**The login flow disconnects**

The flow keeps its temporary authorization state in memory while the WebSocket is open. Refresh the page and start again; no partial Session is saved.

**The homepage says the Session is invalid**

The Session may have been revoked or copied incorrectly. Delete the `TELEGRAM_SESSION` Secret, Deploy, refresh the homepage, and generate a new one.

**The homepage cannot verify the Session**

The Worker may temporarily be unable to reach Telegram. Refresh later and inspect Cloudflare Observability logs. A local VPN on your computer does not change Cloudflare's server-side network route.

**The name does not change every minute**

Check that the Cron Trigger exists and that its expression is exactly `* * * * *`. Cron changes may take up to 15 minutes to propagate. Then inspect Observability logs.

**The logs show `flood_wait`**

Telegram has temporarily restricted profile updates. Stop or remove the Cron Trigger while the restriction is active. Do not keep triggering the same action every minute during a FloodWait. Re-enable the trigger only after the cooldown has passed.

## Important limitations

- Telegram does not publish a guaranteed safe rate for changing profile names every minute. This cadence is frequent and may trigger Telegram restrictions. Use it at your own discretion.
- If Telegram returns FloodWait, the current invocation stops. TimePulse does not retry aggressively.
- Cloudflare Cron is not guaranteed to execute at the exact second.
- The Worker imports the Session into temporary in-memory storage for each invocation; it does not keep a long-lived Telegram connection.
- Mathematical Bold digits are Unicode characters and may render differently in some Telegram clients.
- TimePulse is an unofficial third-party project and is not affiliated with Telegram or Cloudflare.

## Build from source

The source repository supports local testing and building:

```bash
npm install
npm test
npm run build
```

The build produces `worker.js` and `mtcute-simd.wasm` in the repository root. GitHub Releases publish both files as deployment assets.

## License

MIT. See [LICENSE](LICENSE).
