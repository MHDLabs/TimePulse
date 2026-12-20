# Bot-Hosting Deployment Checklist

> **Wispbyte status:** The recorded free-tier deployment was brought online on 14 December 2026. The owner completed browser-based Telegram sign-in and confirmed that the existing Last Name service is working. The owner also reported successful Telegram account connections for the second and third member users on 20 December 2026. Separate Last Name activation and restart recovery for those member accounts have not been independently confirmed.
>
> **Product scope:** The target version requires manual owner approval, a maximum of five approved regular users, equal feature access and no resource-monitoring system. This documentation branch does not implement these behaviors. Until the implementation is merged and deployed, the selected branch may still have the earlier access model.

This checklist is for the separate Bot-Hosting setup. Wispbyte verification must not be treated as evidence that Bot-Hosting has been tested.

## 1. Verify the repository revision

Before creating a deployment, open the repository and confirm that the selected branch contains:
- main.py at the repository root;
- requirements.txt at the repository root;
- src/timepulse/ with the application modules;
- migrations/ with all migrations required by the selected code;
- .env.example and the current README files.

Select the intended branch explicitly. Use main only after the desired implementation has been merged there. A documentation-only branch does not enable manual approval or the five-user cap in application code.

## 2. Create the deployment

Use the public GitHub deployment wizard:

https://bot-hosting.net/deploy?source=github&repo=MHDLabs/TimePulse&branch=main&name=TimePulse

Select Application, the public GitHub repository, the intended branch and Python 3.11 or newer. Python 3.14.10 ran successfully on Wispbyte, but Bot-Hosting runtime compatibility still needs its own verification. Keep main.py as the entry file and install dependencies from requirements.txt.

## 3. Configure environment values

Set the following in the host's Environment settings. Mark credentials and encryption material as Secret.

| Name | Required value |
|---|---|
| BOT_TOKEN | Token created by BotFather |
| OWNER_TELEGRAM_ID | Numeric Telegram ID of the single bot owner |
| API_ID | Numeric API ID from my.telegram.org/apps |
| API_HASH | 32-character hexadecimal API Hash from Telegram |
| SESSION_ENCRYPTION_KEY | URL-safe Base64 of 32 random bytes |
| SESSION_ENCRYPTION_KEY_ID | Stable non-secret identifier, such as primary-2026-12 |
| PUBLIC_BASE_URL | Exact HTTPS origin activated in the hosting provider |

Optional settings:
- DATABASE_PATH=data/timepulse.sqlite3
- AUTH_LINK_TTL=300
- AUTH_MAX_ATTEMPTS=5
- LOG_LEVEL=INFO

Bot-Hosting supplies SERVER_PORT; do not set it to a guessed port. The app binds to 0.0.0.0 on the provided value.

Keep a protected recovery copy of the encryption key separate from the database and every backup. Losing the key makes stored Telegram sessions unrecoverable.

## 4. Storage and network

- Keep data/ on persistent deployment storage.
- Use one application process and one SQLite database file.
- Activate the public HTTPS domain and use that exact origin as PUBLIC_BASE_URL.
- Do not use the direct node IP/port as the authentication URL.
- Confirm that outbound Telegram Bot API and MTProto connections are permitted.
- Do not run multiple replicas against the same SQLite database.

## 5. Access approval checks

After deploying the version that implements manual approval, verify:

1. A new person sends /start in a private chat.
2. The bot creates a pending request and notifies the configured owner.
3. The pending user cannot connect an account, access settings, start automation or read account data.
4. A non-owner cannot approve or reject requests, including by invoking a stale callback.
5. The configured owner can approve a pending request.
6. The approved user can proceed to share their own Telegram contact and authenticate.
7. The configured owner can reject another pending request.
8. The rejected user remains unable to use bot features.
9. No more than five regular users can be approved at the same time.
10. Pending and blocked users do not occupy a slot; the owner is not counted as a regular user.
11. When a user's access is revoked, that user loses bot and automation access and the released slot can be used for another approval.
12. All approved users see the same features. There are no plans, subscriptions, payments or paid feature gates.

Capacity must be checked atomically. Test concurrent approvals at the boundary so the approved-user count cannot exceed five.

## 6. Telegram account and profile checks

For each approved test user:

1. Share only the user's own Telegram contact through Telegram's contact-sharing button.
2. Open the short-lived sign-in link using the configured HTTPS domain.
3. Enter the Telegram login code only in the browser page.
4. Enter the 2FA password there only if Telegram requests it.
5. Confirm that the final MTProto identity matches the requesting user's Telegram ID.
6. Verify that one user's account, profile settings and reports cannot be accessed by another user.
7. Verify Daily Name and Daily Bio scheduling with the selected timezone.
8. Verify Bio Clock updates at the configured conservative interval and skips unchanged values.
9. Verify Themes do not cause unrelated profile fields to be overwritten.
10. Verify Restore does not overwrite a manual profile change made after TimePulse last changed that field.
11. Verify each user can see only their own activity and error reports.

A successful /health response proves only that the HTTP listener is reachable. It does not prove Telegram Bot API, MTProto, account authorization or profile automation.

## 7. Restart and recovery checks

- Confirm that encrypted verified sessions restore after a process restart for approved users.
- Confirm that pending browser login challenges do not survive restart.
- Confirm that pending or blocked users do not regain access through session restoration.
- Confirm that previously enabled automations resume only for approved users and according to their persisted state.
- Confirm that Restore snapshots and per-user settings remain associated with the correct account.

## 8. Backup and recovery

Create a consistent backup using SQLite's online backup API:

~~~bash
python tools/backup_database.py --database data/timepulse.sqlite3 --destination backups --keep 7
~~~

Backups contain encrypted MTProto session material and must be protected. The encryption key must not be stored in the same backup directory.

Restore is manual: stop the process, replace the database file with the backup, remove stale -wal and -shm files, restrict permissions to the owner, keep the same SESSION_ENCRYPTION_KEY and key ID, then start and verify the owner and approved-user flows. Complete a restore drill on the actual provider before relying on backups.

## 9. Product non-goals

The initial deployment does not require or include:
- CPU, RAM, disk or container resource monitoring;
- resource alerts or a resource dashboard;
- advanced administration or administrative analytics;
- configurable user limits, plans, tiers, subscriptions or payments;
- public self-registration;
- multiple application processes or horizontal scaling.

The only owner controls required are pending-request approval/rejection, viewing the approved-user list and revoking a user's access.

## 10. Go-live gate

Do not consider the target version production-ready until the following are demonstrated on the real deployment:

- owner-only approval and rejection;
- correct five-approved-user capacity enforcement, including concurrent approval attempts;
- denial of all bot and account actions for pending or blocked users;
- successful contact validation and MTProto login for approved users;
- correct rejection of a mismatched Telegram account identity;
- persistent encrypted session across a process restart;
- correct timezone-aware profile updates;
- safe behavior during Telegram FloodWait and temporary network loss;
- safe Restore when the profile was manually changed;
- per-user report isolation;
- a working database backup and restore drill.

If remote logout cannot be confirmed, retain the revocation-pending recovery state and revoke the session manually from Telegram's Devices settings.
