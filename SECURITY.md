# Security Policy

## Scope

TimePulse handles a Telegram MTProto user session. A leaked session string can grant access to the associated Telegram account.

## Interactive login

The setup page handles Telegram login through a same-origin WebSocket connection to the user's own Cloudflare Worker.

- The Worker reads `API_ID` and `API_HASH` from Cloudflare Secrets. The API Hash is not sent to the browser.
- The phone number, login code, and Two-Step Verification password are processed in Worker memory for the lifetime of the login WebSocket.
- TimePulse does not write those login values or the generated Session String to an application database or application logs.
- The generated Session String is sent back to the browser once. The owner must manually save it as the `TELEGRAM_SESSION` Cloudflare Secret.
- Cloudflare operates the Worker runtime and processes its network traffic. Do not use a Worker deployment or account you do not control.
- The setup page and `/auth` WebSocket do not currently authenticate Worker ownership. The same-origin `Origin` check is not owner authentication. Anyone who can reach the Worker URL may access the setup flow. Keep the URL private while setup is available. Owner access control has intentionally not been added in the current update.
- The per-isolate login attempt limit is best-effort abuse protection, not an authentication system.

## Reporting

Please do not publish session strings, API hashes, phone numbers, login codes, Two-Step Verification passwords, or other credentials in GitHub issues.

Report security vulnerabilities privately through GitHub's **Report a vulnerability** feature when available, or contact the repository maintainer through a private channel.

## User responsibilities

- Store `API_HASH`, `TELEGRAM_SESSION`, and `CONTROL_TOKEN` only as Cloudflare Worker Secrets.
- Never commit secrets, local environment files, or generated credentials.
- Treat the Telegram Session String like the account password.
- Revoke the TimePulse session from Telegram **Settings → Devices** if it may have been exposed.
- Use a unique, high-entropy `CONTROL_TOKEN` if enabling the manual endpoint.
