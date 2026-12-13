# Security Policy

## Scope

TimePulse handles a Telegram MTProto user session. A leaked session string can grant full access to the associated Telegram account.

## Reporting

Please do not publish session strings, API hashes, phone numbers, or other credentials in GitHub issues.

Report security vulnerabilities privately through GitHub's **Report a vulnerability** feature when available, or contact the repository maintainer through a private channel.

## User responsibilities

- Store `API_HASH`, `TELEGRAM_SESSION`, and `CONTROL_TOKEN` only as Cloudflare Worker Secrets.
- Never commit secrets, local environment files, or generated credentials.
- Restrict repository access if adding private operational notes.
- Revoke the TimePulse session from Telegram **Settings → Devices** if it may have been exposed.
- Use a unique, high-entropy `CONTROL_TOKEN` if enabling the manual endpoint.
