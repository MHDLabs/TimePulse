# Authentication

> This is the intended authentication design. The flow is not implemented yet.

## Security model

TimePulse uses MTProto to access a Telegram account. A Telethon session is an account-level credential, not a limited profile-edit permission. The login code, two-step verification password, and resulting session must be treated as highly sensitive.

Version 1 permits only the configured owner. The owner shares their own Telegram contact, and the connected MTProto account must match that same Telegram user ID. Future users will need an explicit, independently verified account-linking policy.

## Authentication state machine

~~~text
pending
  ├── link exchanged → pending
  ├── valid code ─────┬── login complete → completed
  │                   └── 2FA required → pending
  ├── expiry ────────────→ expired
  ├── attempt limit ─────→ failed
  └── owner cancellation → cancelled
~~~

The state stored in SQLite contains only challenge metadata and hashes. The temporary Telethon client, phone number, phone_code_hash, login code, and 2FA password remain in process memory only.

## Intended workflow

1. The owner starts the bot. The bot checks the sender's numeric Telegram user ID against OWNER_TELEGRAM_ID.
2. The owner shares their own contact with Telegram's contact-sharing button.
3. The bot requires the contact's user_id to equal the sender's Telegram user ID. Missing IDs, forwarded contacts, and contacts belonging to another person are rejected.
4. The bot normalizes the phone number for the login request and creates a pending account/challenge record.
5. Telethon connects with a temporary in-memory session and calls send_code_request. Do not use an interactive start() flow in a server process.
6. The bot generates a cryptographically random link token with at least 256 bits of entropy. Only its SHA-256 hash is stored.
7. The link carries the bearer token in the URL fragment, not in the query string. The fragment is exchanged by a same-origin POST request and then removed from the browser address/history.
8. On successful exchange, the server issues a random browser-session token in a __Host- cookie with Secure, HttpOnly, SameSite=Strict, and Path=/; no Domain attribute is set. Only the hash of this token is stored.
9. The owner enters the Telegram login code in the browser page. The server calls Telethon sign_in with the original phone and phone_code_hash.
10. If Telegram requires two-step verification, the page asks for the password and the server calls the appropriate password flow. Never ask for either secret in Telegram chat.
11. The authenticated identity is checked using Telethon's account identity. In version 1, it must equal OWNER_TELEGRAM_ID and the contact identity validated in step 3.
12. The StringSession is encrypted and saved with the account metadata in one database transaction. Only after the transaction succeeds is the challenge marked completed and the temporary state discarded.
13. The temporary login client is disconnected, the bot's link message is deleted on a best-effort basis, and the management menu becomes available.

Telegram chooses the code delivery channel. The bot must not promise SMS or any other specific channel; it may display only the delivery information returned by Telegram.

## Challenge requirements

- One active challenge per user in version 1.
- Random, single-use link token; store only its hash.
- Short expiry; default AUTH_LINK_TTL=300 seconds.
- Browser token is separate from the original link token and is also stored only as a hash.
- Bind every challenge to the internal user and pending account IDs.
- Enforce per-user and per-challenge limits for link creation, code submission, and password submission.
- Consume the link token atomically so concurrent requests cannot redeem it twice.
- Expire, cancel, or fail challenges after timeout, attempt exhaustion, owner cancellation, or authentication error.
- Check Origin for state-changing browser requests and accept only the configured public host.
- Never trust Host, X-Forwarded-Host, or X-Forwarded-For to construct a public link or identify the owner.
- Return generic browser errors that do not reveal whether a phone number or account exists.

## Browser requirements

The page is temporary and contains no permanent dashboard, third-party scripts, analytics, external fonts, or remote assets.

Responses must include restrictive headers, including a strict Content Security Policy, Referrer-Policy: no-referrer, Cache-Control: no-store, and appropriate anti-framing/content-type protections. Credential submission must use HTTPS and POST bodies, never query parameters.

The application runs behind Bot-Hosting's HTTPS Edge. It must reject unexpected hosts and requests that do not arrive with the expected forwarded HTTPS context. This header check is a transport guard, not user authentication: challenge possession and Telegram identity verification remain mandatory. Never log request bodies.

## Process restart and cleanup

Pending login state is intentionally not resumable across process restarts. On startup, all non-terminal challenges from a previous process must be invalidated, pending account placeholders cleaned up or marked for retry, and temporary clients recreated only after the owner starts a new flow.

This avoids persisting phone_code_hash, login codes, passwords, or partially authorized Telethon sessions. A restart during login means the owner starts again from the bot.

Expired and abandoned challenges are cleaned up periodically. Cleanup must not delete an active account's encrypted session.

## Failure behavior

- Invalid code: increment attempts; keep the challenge only while within its limits.
- 2FA required: transition to the password step without storing the password.
- Wrong 2FA password or too many failures: invalidate the challenge and disconnect the temporary client.
- Identity mismatch: do not persist the session; discard temporary state and reject the account.
- Encryption or database failure: do not report success; keep services disabled and clean up the temporary client.
- Unexpected state, expired token, or ownership mismatch: fail closed.

## Revocation

The bot must distinguish pausing services from revoking the MTProto session.

Revocation first stops new service work, then attempts Telegram logout while the client is available. If logout succeeds, delete the encrypted session and mark the account revoked. If Telegram cannot be reached, mark revocation as pending, keep the account disabled, and instruct the owner to terminate the session from Telegram's active sessions/devices. Do not claim that deleting the local ciphertext alone revokes the Telegram authorization.

See [DATABASE.md](DATABASE.md) and [../SECURITY.md](../SECURITY.md).
