# Security Policy

TimePulse is being rewritten in Python; the application is not implemented yet. This document states the security requirements the implementation must meet. It is a design commitment, not a description of running code.

## The core fact: an MTProto session is an account credential

An MTProto session grants account-level access to the Telegram account. It is **not** a narrowly scoped "edit my profile" permission. Anyone holding a usable session can act as the account within Telegram's rules. Every rule below follows from that.

- Never store a raw session in GitHub, public artifacts, issue attachments, logs, or chat messages.
- Never publish database backups, session files, or encryption keys.
- If a session or key is exposed, revoke/terminate the session from Telegram's active-sessions settings and rotate the encryption key; do not just delete a file and assume safety.

## Session confidentiality and encryption at rest

- Session data is encrypted before it is persisted (planned: `cryptography`, with the key supplied via `SESSION_ENCRYPTION_KEY` from the environment).
- The encryption key is never stored in the repository or in the same backup as the database it protects.
- Plaintext session material exists only in memory, only while needed.

## External secret management

- `BOT_TOKEN`, `API_ID`, `API_HASH`, `SESSION_ENCRYPTION_KEY`, and the owner identity come from environment variables / the hosting platform's secret settings.
- Secrets are never committed, never baked into images or artifacts, and never printed in logs or error messages.
- `.env` files and local data directories are git-ignored; a committed secret must be treated as compromised and rotated.

## Login challenge security

- Authentication links are cryptographically random, single-use, short-lived (planned default TTL: 300 seconds), bound to the authorized owner, and rate-limited.
- Only a hash of the challenge token is stored.
- The bearer token travels in the URL fragment, is exchanged for a server-side challenge, and is removed from browser history after exchange. Credentials never appear in URL query parameters.
- Login codes and two-step verification passwords are entered only on the temporary HTTPS page. They are never requested in Telegram chat, never logged, and never persisted raw.
- Telegram chooses how a login code is delivered; it is not always SMS, and the UI must not promise a channel.
- Challenges are invalidated after use, expiry, or failure limits. Authentication fails closed: any doubt means no session is activated.
- Deleting the Telegram message that carried the link is best-effort cleanup, not a guarantee.

## Browser security

- The authentication page is temporary and minimal: no permanent dashboard, no third-party assets, no analytics.
- Responses should carry restrictive headers (for example a strict Content-Security-Policy, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`) so tokens and codes do not leak through referrers or caches.
- Forms submit over HTTPS only.

## Authentication rate limits

- Code requests, link generation, and code/password attempts are rate-limited per owner and per challenge.
- Repeated failures invalidate the challenge and require starting over from the bot.

## Sensitive log redaction

- Logs must redact tokens, login codes, passwords, session material, phone numbers beyond what is strictly needed, and full authentication URLs.
- Error reporting must not include request bodies from the authentication endpoint.

## Telegram account authorization

- Only the configured owner (`OWNER_TELEGRAM_ID`) may use the bot's management interface.
- The shared contact must belong to the sender; a forwarded or third-party contact is rejected.
- After MTProto login, the authenticated account's Telegram user ID must match the authorized owner before the session is stored or any service is enabled.

## Session revocation

- The owner must be able to pause services and revoke access from the bot.
- Revocation disables processing, invalidates pending authentication challenges, attempts MTProto logout, and deletes the stored encrypted session.

## Data retention

- Store only what the services need: encrypted session, service configuration, and minimal operational state.
- Expired challenges and stale authentication state are cleaned up automatically.
- Deleting the owner's data removes the encrypted session and service state.

## Backup confidentiality

- Database backups contain an encrypted account credential and must be handled as secrets: encrypted in transit and at rest, access-controlled, and never stored together with the encryption key.

## Incident response

If a token, session, key, or database may have been exposed:

1. Terminate the Telegram session from the account's active-sessions settings.
2. Rotate the bot token (BotFather) and the session encryption key.
3. Invalidate pending authentication challenges.
4. Review logs for unauthorized use, with redaction rules still applied when sharing them.
5. Only then re-authenticate through the normal flow.

## Reporting

Report security issues privately to the maintainer through the MHDLabs organization rather than opening a public issue with sensitive details. Never include real tokens, codes, sessions, or phone numbers in a report.
