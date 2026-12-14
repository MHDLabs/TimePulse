# Authentication (planned)

> This documents the intended authentication workflow. It is **not implemented yet**.

## Why this flow exists

TimePulse acts on the owner's Telegram account through MTProto, so it needs a real Telegram login. An MTProto session is an account-level credential, not a limited profile-editing permission. The flow below is designed so that login secrets never travel through Telegram chat and the resulting session is stored encrypted, bound to the authorized owner.

## Intended workflow

1. The user starts the Telegram bot.
2. The bot checks the Telegram user ID against the authorized owner (`OWNER_TELEGRAM_ID`). Anyone else is refused.
3. The user shares their own phone number using Telegram's contact-sharing button.
4. The bot validates that the shared contact belongs to the sender. A contact belonging to someone else is rejected.
5. Telethon requests a Telegram login code for that number. **Telegram chooses the delivery mechanism** — the code may arrive inside Telegram or by another channel Telegram selects; it is not always SMS, and the bot must tell the user where Telegram said it sent the code without promising a channel.
6. The bot generates a cryptographically random, single-use, short-lived authentication link and sends it in the private chat.
7. The user opens the temporary HTTPS page.
8. The user enters the Telegram login code on that page.
9. If Telegram requests a two-step verification password, the browser form asks for it there.
10. Telethon completes authentication.
11. The authenticated Telegram account identity is checked against the authorized owner. A mismatch aborts the flow and discards the session.
12. Session data is encrypted and persisted in SQLite.
13. The authentication challenge is invalidated.
14. The temporary authentication message is removed where possible (best-effort; see below).
15. The Telegram management interface becomes available.

## Security requirements

- **Never ask for the login code or 2FA password in Telegram chat.** They are entered only on the temporary HTTPS page, never logged, and never persisted raw.
- **No credentials in URL query parameters.** The temporary bearer token travels in the URL fragment (`#...`), which browsers do not send to the server or include in referrers. The page exchanges it for a server-side challenge and removes it from browser history after exchange.
- **Hash-only storage.** Only a hash of the challenge token is stored in the database.
- **Single-use and expiry.** A challenge is consumed on use, expires after a short TTL (planned default: 300 seconds, `AUTH_LINK_TTL`), and is invalidated after too many failed attempts.
- **Rate limiting.** Code requests, link generation, and submission attempts are rate-limited.
- **Owner binding.** A challenge is bound to the authorized owner and to the phone number/contact that started the flow; it cannot be replayed for another account.
- **Identity verification.** The logged-in account's Telegram user ID must equal the authorized owner before the session is stored or any service is enabled.
- **Encryption at rest.** The persisted session is encrypted with a key from the environment (`SESSION_ENCRYPTION_KEY`); see [../SECURITY.md](../SECURITY.md).
- **Best-effort message deletion.** Deleting the Telegram message that carried the link reduces exposure but is not an absolute guarantee (the user may have copied it, clients may cache it). The single-use, short-lived design is the real protection.
- **Fail closed.** Any error, mismatch, timeout, or ambiguity aborts authentication and leaves no usable session behind.
- **Cleanup.** Expired or abandoned challenges and partial login state are cleaned up automatically.

## Revocation

From the bot, the owner can pause services or revoke access entirely. Revocation disables processing, invalidates pending authentication links, attempts MTProto logout, and deletes the stored encrypted session.
