# Authentication

Authentication is implemented by auth_service.py and web_auth.py. The target access model requires manual approval before a regular user can connect a Telegram account. OWNER_TELEGRAM_ID identifies the single configured owner.

## Security model

A Telethon session is an account-level credential, not a permission limited to profile editing. Login codes, two-step verification passwords, temporary session state and persisted StringSessions are highly sensitive.

The Telegram account authenticated through MTProto must have exactly the same Telegram user ID as the requesting TimePulse user's stored telegram_user_id. The user must share their own Telegram contact using Telegram's contact-sharing button. Missing contact.user_id or another person's contact is rejected. This check is performed before requesting the login code and again after MTProto sign-in.

## Access approval before authentication

1. A person opens the bot in a private chat and sends /start.
2. The bot creates or resolves a pending user record and notifies the configured owner.
3. The person cannot share a contact for sign-in, request a login link, connect an account or use profile features while pending.
4. Only the configured owner can approve or reject the request.
5. The approval operation checks that fewer than five regular users are already approved. The check and state change must be atomic.
6. If the limit is full, the request remains pending. Pending and blocked users do not occupy a slot; the owner is not counted as a regular user.
7. After approval, the user can begin account authentication.

Every handler and callback must check approval state. Hiding buttons from pending users is not sufficient authorization.

## Telegram sign-in flow

1. The approved user shares their own contact. The bot verifies the sender ID and the contact's user_id, then normalizes the international phone number.
2. The server creates the pending account and challenge rows and a cryptographically random token with 256 bits of entropy. Only its SHA-256 hash is stored in SQLite.
3. Telethon connects using an in-memory StringSession and requests a login code. Telegram chooses the delivery channel; TimePulse does not promise SMS.
4. The bot sends the short-lived HTTPS browser link only after Telegram accepts the code request.
5. The browser removes the token fragment from its visible URL/history and exchanges the token through a same-origin endpoint.
6. The server atomically consumes the one-time link and sets a Secure, HttpOnly, SameSite=Strict, host-only cookie.
7. The user enters the login code only in the HTTPS browser page.
8. If Telegram requires two-step verification, the user enters the password only in that browser page.
9. Immediately after Telegram accepts sign-in, encrypt the StringSession with AES-256-GCM and store it with revocation_pending status until identity verification completes.
10. Verify the authenticated account identity against the requesting user's Telegram ID from the database.
11. Promote the encrypted session to active only after exact identity verification and an atomic database commit.
12. The temporary client becomes the managed account client and the bot confirms the connection.

If the process restarts after Telegram accepts sign-in but before final promotion, the encrypted account row remains revocation_pending. Startup restores this temporary session only to attempt remote logout; it never activates it automatically.

## State and restart behavior

The database stores challenge metadata and token hashes. Phone number, phone_code_hash, temporary Telethon client, login code and 2FA password remain in process memory. Pending login flows do not survive restart.

If Telegram accepted sign-in but verification did not finish, retain only the encrypted recovery session in revocation_pending until remote logout is confirmed or Telegram reports that the session is no longer authorized. The user must receive approval and start a fresh login after cleanup.

A pending or blocked user's stored Telegram session must not grant access to the bot or scheduler. Only approved users can restore active service clients. Blocking access pauses the user's services and disconnects the cached client without deleting the encrypted session. If the user is approved again, services remain paused until the user enables them.

## Limits

- One pending authentication challenge per user.
- Link TTL defaults to 300 seconds (allowed range 60 to 1800) and covers the entire browser flow.
- Code/password failures share a bounded attempt counter; the default maximum is five.
- Browser session is independent from the original link token.
- Link redemption is atomic and single-use.
- HTTP body size is capped.
- Browser POSTs require the canonical Origin, expected Host and forwarded HTTPS context.
- Unexpected hosts and direct non-HTTPS access are rejected.

The initial product capacity is five approved regular users. This is not a per-user rate limit or subscription quota.

## Browser and reverse-proxy requirements

The browser page uses same-origin JSON POSTs. The token fragment is cleared before the exchange request, and the browser session is carried only in a Secure, HttpOnly cookie. The application does not derive authentication links from request Host headers.

The hosting Edge terminates public HTTPS and forwards the request to the application. The application requires X-Forwarded-Proto: https for the browser flow and validates Host against PUBLIC_BASE_URL. Do not expose the direct node port as the authentication URL.

## Errors and cleanup

The bot never asks for login codes or 2FA passwords in chat. User-facing errors are generic and do not include raw Telethon exception text. Temporary clients are disconnected on failure or expiry. If a temporary client has completed Telegram sign-in, TimePulse first attempts to persist an encrypted recovery session in revocation_pending state.

A normal application shutdown disconnects stored authenticated clients without logging them out. Transient connection failures do not by themselves mark a stored account as revoked.

## Logout and access revocation

Revoking a user's TimePulse access is not the same as remote logout from Telegram. The simple owner action blocks bot access, pauses the user's automations and disconnects the cached client while retaining the encrypted session. Remote logout remains a separate account-disconnection operation and must report whether Telegram confirmed revocation.
