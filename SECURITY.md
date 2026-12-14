# Security Policy

> TimePulse is still in the documentation and architecture phase. This policy defines requirements for the future implementation; it does not describe a running service.

## Security boundary

A Telethon MTProto session grants account-level access. It is not limited to changing the profile. Anyone who obtains a usable session may act as that Telegram account.

Treat the following as secrets:

- Telegram Bot API token;
- Telegram API hash and private deployment configuration;
- session encryption key;
- plaintext StringSession and temporary Telethon authorization state;
- login codes, two-step verification passwords, browser challenge tokens, and browser-session tokens;
- database files and backups, because they contain encrypted account credentials and authentication metadata.

## Session encryption at rest

Use cryptography AES-256-GCM for session envelopes.

- SESSION_ENCRYPTION_KEY must decode to exactly 32 random bytes.
- Generate a fresh 96-bit nonce for every encryption operation. Never reuse a nonce with the same key.
- Store the nonce with the ciphertext and authentication tag in a versioned envelope.
- Authenticate the account ID, owner ID, and envelope format version as associated data.
- Store a non-secret SESSION_ENCRYPTION_KEY_ID with each encrypted session to support deliberate key rotation.
- Reject invalid tags, unknown key IDs, malformed envelopes, owner mismatches, and unsupported versions. Never fall back to plaintext.
- Keep the key outside SQLite, Git, deployment files, and backups. Only the encrypted session envelope is stored in the database.

Plaintext session material may exist only in process memory while required. Do not write Telethon's default SQLite session file to disk. Use an in-memory StringSession and pass its contents through the encrypted storage boundary.

Key rotation must be a controlled decrypt-and-re-encrypt operation: verify the new ciphertext before retiring the old key. Keep recovery material protected and separate from the database backup.

## Secret management

Read secrets from environment variables or the hosting platform's secret settings:

- BOT_TOKEN
- API_ID, API_HASH
- OWNER_TELEGRAM_ID
- SESSION_ENCRYPTION_KEY, SESSION_ENCRYPTION_KEY_ID

Never commit real values, add them to issue comments, paste them into logs, or include them in test fixtures. A secret that enters Git history must be treated as compromised and rotated; deleting the latest file does not erase the historical value.

The .env file, local data directory, SQLite files, WAL/SHM files, Telethon session files, and logs must remain ignored by Git.

## Authentication links and browser sessions

- Use a cryptographically secure random link token with at least 256 bits of entropy.
- Store only a one-way hash of the token.
- Put the token in the URL fragment, never in the query string or path.
- Exchange it once through a same-origin POST, then remove the fragment from browser history.
- Issue a separate short-lived browser-session token in a __Host- cookie with Secure, HttpOnly, SameSite=Strict, and Path=/; do not set a cookie Domain.
- Store only the browser token hash.
- Bind the challenge to one internal user and pending account.
- Enforce expiry, attempt limits, rate limits, and atomic one-time redemption.
- Invalidate on completion, failure, expiry, cancellation, or process restart.
- Do not derive public links from request Host headers. Use the validated PUBLIC_BASE_URL.
- Validate the expected host and forwarded HTTPS context at the HTTP boundary. Forwarded headers are not identity credentials.

## Login credentials

Login codes and two-step verification passwords:

- are entered only on the temporary HTTPS page;
- are sent only in POST bodies;
- are held in memory only for the authentication operation;
- are never requested or accepted in Telegram chat;
- are never written to SQLite, logs, analytics, traces, or error reports;
- are discarded immediately after success or failure.

Telegram controls the login-code delivery channel. Do not assume it is SMS.

## Browser hardening

The authentication page must be minimal and same-origin. Do not load analytics, external JavaScript, remote fonts, third-party images, or other external assets.

Use restrictive security headers, including a strict Content Security Policy, Referrer-Policy: no-referrer, Cache-Control: no-store, frame protection, and content-type protection. Check the request Origin for state-changing endpoints. Never log authentication request bodies.

The hosting Edge terminates public TLS and forwards plain HTTP to the application. The app must use the expected public HTTPS domain and reject requests without the expected forwarded HTTPS context. Do not assume that the platform's direct node port is encrypted.

## Authorization and tenant isolation

Version 1 allows only OWNER_TELEGRAM_ID. The bot must reject unauthorized users before executing application actions or exposing private status.

The shared contact must identify the sender. After MTProto login, the account ID must match the configured owner before the session is persisted or a service is started.

All private database reads and writes must be scoped by internal user_id. Account and service ownership must be checked together. Never rely on a Telegram username, display name, phone number, callback data, or user-supplied account ID as authorization.

Future multi-user support must add explicit onboarding and cross-user isolation tests before it is enabled.

## Logging and error handling

Use structured logs with a central redaction layer. Never log tokens or full authentication URLs, codes, passwords, session strings, authorization keys, full phone numbers, authentication request bodies, encryption keys, or database contents.

Log safe identifiers such as internal challenge IDs, service keys, status transitions, and sanitized error codes. Avoid dumping raw exception objects when they may contain request or authentication data.

## Revocation and deletion

Pausing a service is not the same as revoking a Telegram session.

Revocation must stop service tasks, attempt MTProto logout, and only then remove the encrypted local session when logout is confirmed. If Telegram is unavailable, keep the account disabled with a revocation_pending state and direct the owner to terminate the session in Telegram's active sessions/devices.

Deleting local ciphertext alone does not invalidate a remote Telegram authorization. Data deletion must also remove service configuration and pending challenges for the selected owner, while retaining no unnecessary personal information.

## Database backups

A database backup contains an encrypted account-level credential and must be treated as sensitive.

- Use SQLite's online backup API or a controlled checkpoint/shutdown export.
- Do not copy only the main SQLite file during active WAL writes.
- Keep the encryption key separate from the database and all backups.
- Encrypt backups in transit and at rest, restrict access, and test restoration.
- Treat hosting restore points as an additional recovery mechanism, not the only backup.

## Incident response

If a session, key, token, or database may have been exposed:

1. Stop TimePulse services and disable the affected account.
2. Terminate the affected Telegram session using Telegram's active sessions/devices. If possible, use a valid client to log out.
3. Rotate the bot token if it may have been exposed.
4. Rotate the session encryption key using a verified re-encryption procedure; do not simply replace the key and make existing sessions unreadable.
5. Invalidate all pending authentication challenges.
6. Review sanitized logs and deployment access.
7. Re-authenticate only after containment.

## Reporting

Report security issues privately to the maintainer through the MHDLabs organization. Never include real tokens, codes, sessions, keys, or phone numbers in a public issue.
