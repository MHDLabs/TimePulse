# Security Policy

## Security boundary

A Telethon session grants account-level access. It is not limited to changing the profile. The following values are secrets:

- Telegram Bot API token;
- Telegram API Hash;
- session encryption key;
- plaintext StringSession and temporary Telethon authorization state;
- login codes and two-step verification passwords;
- browser challenge and browser-session tokens;
- SQLite database files and backups.

## Session encryption at rest

Persistent Telethon sessions use AES-256-GCM.

- `SESSION_ENCRYPTION_KEY` must decode to exactly 32 random bytes.
- Each encryption operation uses a fresh 96-bit nonce.
- The authenticated envelope stores its format version, key ID, nonce and ciphertext/tag.
- Associated data binds the ciphertext to the owning TimePulse user and internal Telegram account ID.
- Unknown key IDs, malformed envelopes, owner mismatches and invalid authentication tags fail closed.
- Plaintext sessions must never be written to the default Telethon SQLite session file or to logs.

The current release uses one active encryption key. Automated key rotation is not implemented and no rotation tool is provided. Changing the key or key ID alone makes stored sessions undecryptable and forces re-authentication, and the previous remote session may remain authorized in Telegram until it is revoked from Devices. A safe rotation would need a controlled offline migration that decrypts with the old key, encrypts with a new key, verifies every new envelope, and only then retires the old key. Keep a secure recovery copy separate from database backups.

## Login protection

- Registration is open to anyone who starts the bot in a private chat. The configured `OWNER_TELEGRAM_ID` is the single owner; every other registered user receives the `member` role.
- Contact sharing must include the sender's own Telegram ID.
- The authenticated MTProto account identity must exactly match the requesting user's Telegram ID.
- There are no invitations, user quotas or automatic suspension; open registration is an explicit limitation of the current release.
- Login links use 256-bit random tokens and are stored only as SHA-256 hashes.
- Tokens are single-use, short-lived and delivered in the URL fragment, never the query string.
- The browser uses a separate hashed session token in a Secure, HttpOnly, SameSite=Strict, host-only cookie.
- Browser requests validate Host, HTTPS forwarding and Origin.
- Login code and 2FA password are accepted only by the temporary browser page, never in chat.
- The contact message containing the phone number stays in the private bot chat history; TimePulse does not delete it. The login-link message is deleted best-effort after completion or cleanup.
- There is no per-IP rate limiting on the browser endpoints. Protection rests on the 256-bit token, single-use redemption, the flow deadline and the bounded code/password attempt counter.
- Phone numbers, login codes, 2FA passwords and phone-code hashes are memory-only and invalidated on restart. Immediately after Telegram accepts a login, an encrypted recovery StringSession may be stored under `revocation_pending`; startup uses it only to revoke an unfinished login and never to activate it automatically.
- Code/password attempts are bounded.

## Logging and errors

Do not log phone numbers, authentication codes, passwords, token values, API hashes, session strings, cookies or request bodies. User-visible errors must not contain raw exception text or sensitive response payloads. Log sanitized error classes and stable service error codes.

Implemented controls: application log sites record exception class names rather than payloads, the aiohttp access log is disabled, the Telethon logger is forced to `ERROR`, and a root-handler filter redacts the configured bot token, API hash and encryption key plus bot-token-shaped strings. The filter rewrites the formatted message only; it does not sanitize exception tracebacks, so `exc_info` logging must not be added around authentication code. Secret-bearing settings and cipher objects exclude secret fields from their `repr`.

## Revocation

Local deletion is not equivalent to remote Telegram logout. TimePulse marks disconnect complete only after remote logout is confirmed. If confirmation fails, the account remains `revocation_pending`, services are paused and encrypted session material is retained for retry. Authenticated-but-unverified sessions use the same state so a process restart can revoke them safely. If the platform cannot complete remote logout, revoke the device session manually from Telegram's Devices settings. A revocation-pending client is kept in a separate logout-only pool and must never be returned to services. An owner may confirm manual revocation only after actually ending the session in Telegram Devices; the confirmation erases local recovery material but cannot remotely revoke a session by itself.

## Operational safeguards

- Keep the database on persistent local storage and back it up consistently.
- Keep the encryption key separate from the database and backups.
- Do not commit `.env`, database files, session files, logs or production secrets.
- If a secret enters Git history, treat it as compromised and rotate it; deleting the latest copy is insufficient.
- Use one process per SQLite file.
- Re-authentication preserves the existing account and service rows, but leaves the service paused; the owner must explicitly enable it again after verifying the reconnect.
- Do not expose the direct unencrypted node port as the public browser login endpoint.

## Reporting

Report security issues privately to the repository maintainers through GitHub private vulnerability reporting if it is enabled for the repository; no public contact address is published. Do not publish usable session material, live login links, API credentials or exploit details in public issues.
