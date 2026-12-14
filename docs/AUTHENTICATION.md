# Authentication

The authentication flow is implemented by `auth_service.py` and `web_auth.py`. Each registered TimePulse user authenticates their own Telegram identity; `OWNER_TELEGRAM_ID` assigns the single owner role.

## Security model

A Telethon session is an account-level credential. It is not a permission limited to profile editing. Login codes, two-step verification passwords, temporary session state and persisted StringSessions are highly sensitive.

The account authenticated through MTProto must have exactly the same Telegram user ID as the requesting TimePulse user's stored `telegram_user_id`. The user must share their own Telegram contact using Telegram's contact-sharing button. Missing `contact.user_id` or another person's contact is rejected. This check is performed both before requesting the login code and after MTProto sign-in.

## Flow

1. A person opens the bot in a private chat and runs `/start`. The bot creates or resolves a `member` profile; the configured owner is already bootstrapped with the `owner` role.
2. The user shares their own contact. The bot verifies the sender ID and the contact's `user_id`; it normalizes the international phone number for the MTProto request.
3. The server creates the pending account and challenge rows and a cryptographically random token with 256 bits of entropy. Only its SHA-256 hash is stored in SQLite.
4. Telethon connects using an in-memory `StringSession` and requests a login code. Telegram chooses the delivery channel; TimePulse does not promise SMS. The link is sent only after Telegram accepts the code request.
5. The bot sends `PUBLIC_BASE_URL/auth#token=...`. The bearer token is in the URL fragment, not the query string or server request path.
6. The browser removes the fragment from its visible URL/history and posts the token to the same-origin exchange endpoint.
7. The server atomically consumes the one-time link and sets a separate `__Host-timepulse` cookie with `Secure`, `HttpOnly`, `SameSite=Strict`, `Path=/` and no `Domain` attribute. Only the cookie token's hash is stored.
8. The owner enters the login code in the browser. The server calls Telethon `sign_in` with the original phone and `phone_code_hash`.
9. If Telethon raises `SessionPasswordNeededError`, the browser requests the two-step verification password and the server calls the password sign-in method.
10. Immediately after Telegram accepts sign-in, the StringSession is encrypted with AES-256-GCM and stored on the account row with `revocation_pending` status. It is not usable by services while identity is unverified.
11. The authenticated account identity is verified against the requesting user's Telegram ID from the database. An identity mismatch is rejected and the new session is remotely logged out best-effort.
12. The verified encrypted session is promoted to `active`, and the challenge completion plus service-row creation are committed in one database transaction.
13. The temporary client becomes the managed account client, the challenge is no longer usable, and the bot confirmation is sent. The link message is deleted best-effort.

If the process restarts after Telegram accepts sign-in but before the final promotion, the encrypted account row remains `revocation_pending`. Startup restores this temporary session only to revoke it; it never activates it automatically. If remote logout cannot be confirmed, the encrypted recovery material remains available for another revocation attempt. If the encryption or database write fails before this recovery record can be persisted, TimePulse still attempts immediate remote logout and instructs the owner to check Telegram's Devices settings if that cannot be confirmed.

## State and restart behavior

The database stores challenge metadata and token hashes. The following values remain in process memory: phone number, `phone_code_hash`, temporary Telethon client, login code, and 2FA password. After Telegram accepts sign-in, a short-lived recovery copy of the StringSession is encrypted at rest on the pending account row and marked `revocation_pending` until verification completes.

Pending login flows do not survive a process restart. Startup cancels their challenges and deletes unauthenticated pending-account rows. If an authenticated recovery session exists, the account manager attempts remote logout and clears it only after Telegram confirms revocation (or reports the session as no longer authorized). The user must start a fresh login after cleanup.

## Limits

- One active challenge per user.
- Link TTL defaults to 300 seconds (allowed range 60 to 1800). It is the deadline for the entire browser flow: the challenge expires at that point even after the link has been exchanged for the browser cookie.
- Code/password failures share a bounded attempt counter; the default maximum is five.
- Browser session is independent from the original link token.
- Link redemption is atomic and single-use.
- HTTP body size is capped.
- Browser POSTs require the canonical Origin, expected Host and forwarded HTTPS context.
- Unexpected hosts and direct non-HTTPS access are rejected.

## Browser and reverse-proxy requirements

The browser page uses same-origin JSON POSTs. The token fragment is cleared before any exchange request, and the browser session is carried only in a Secure, HttpOnly cookie. The page can recover its current code/2FA/finalization step after a refresh by querying the short-lived browser session; login secrets are never stored in browser storage. The application does not derive links from request Host headers.

Bot-Hosting Edge terminates public HTTPS and forwards the request to the application. The application requires `X-Forwarded-Proto: https` on the browser flow and validates the Host against `PUBLIC_BASE_URL`. Do not expose the direct node port as a substitute for the public HTTPS domain.

## Errors and cleanup

The bot never asks for login codes or 2FA passwords in chat. User-facing errors are generic and do not include raw Telethon exception text. Temporary clients are disconnected on failure/expiry. If a temporary client has completed Telegram sign-in, TimePulse first attempts to persist an encrypted recovery session in `revocation_pending` state. It is promoted to `active` only after identity verification and an atomic database commit. A normal application shutdown disconnects stored authenticated clients without logging them out. Transient connection failures do not by themselves mark a stored account as revoked; the account manager retries connection before declaring re-authentication necessary.

## Logout

Disconnect is considered successful only after Telethon confirms remote logout. If Telegram cannot confirm the revocation, the account enters `revocation_pending`, its service is paused, and the encrypted session remains available for a later retry. A process restart retries the remote revocation. If remote logout cannot be completed, the affected user must revoke the session from Telegram's Devices screen before deleting recovery material.
