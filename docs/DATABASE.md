# Database Design

This document describes the existing SQLite ownership model and the small additions required for the private, manually approved five-user target.

## Goals

- One configured owner manually approves regular users.
- A person who starts the bot becomes pending, not automatically authorized.
- At most five regular users can be approved at the same time. The owner is not counted as a regular user.
- Every approved user has the same feature access.
- Every Telegram account, automation, snapshot and report belongs to one TimePulse user.
- Session material is persisted only as authenticated ciphertext.
- Schema changes are migration-based. Released migrations are immutable.

## SQLite policy

Use SQLite with aiosqlite for one application process and one persistent local database file.

- Enable foreign-key enforcement.
- Enable WAL mode for concurrent reads and controlled writes.
- Configure a finite busy timeout.
- Use synchronous=FULL for security-critical account-session commits.
- Use WAL autocheckpointing and a controlled checkpoint on shutdown.
- Restrict the database directory and file to owner-only permissions where supported.
- Serialize database operations through the application database lock.
- Keep write transactions short and use bound SQL parameters.
- Use SQLite's online backup API for consistent backups.

Do not share one SQLite file between application replicas or network-mounted multi-host processes. Horizontal scaling is outside the initial five-user scope.

## Tables

### users

One row represents a person who has interacted with the bot.

Existing fields:
- id: internal integer primary key.
- telegram_user_id: unique numeric Telegram ID.
- role: owner or member.
- status: existing account lifecycle status; keep separate from approval access.
- created_at and updated_at: UTC timestamps.

Target addition:
- access_status: pending, approved or blocked.

The configured owner is bootstrapped as the owner and is always authorized to use the owner interface. New regular users are created with access_status=pending. Only the configured owner can change a member to approved or blocked.

The access_status field must be separate from the existing lifecycle status so blocking bot access does not confuse user access with Telegram account/session lifecycle. All bot handlers, callbacks, account operations and automation jobs must require access_status=approved for regular users.

For the rollout, existing non-owner members must not bypass the new approval rule. The migration/rollout must place them in pending until the owner explicitly approves them. The owner remains approved.

### telegram_accounts

Each connected Telegram account belongs to one TimePulse user.

- id: internal UUID string.
- user_id: owning TimePulse user.
- telegram_user_id: verified Telegram identity.
- status: pending_auth, active, reauth_required, revocation_pending or revoked.
- session_ciphertext: versioned AES-GCM envelope; never plaintext.
- session_key_id and session_format_version: encryption metadata.
- timestamps for creation, update and last successful connection.

A unique Telegram ID prevents one Telegram account from being linked to multiple TimePulse users. Composite ownership references keep account and service ownership consistent.

The existing one-account-per-TimePulse-user behavior remains sufficient for the initial product.

### service_instances and automation settings

Each service instance belongs to one user and one Telegram account.

The current schema stores service key, enabled flag, state, JSON configuration and execution timestamps. The next profile automation work can extend this model with per-user settings for Daily Name, Daily Bio and Bio Clock. Keep configuration as validated data, never executable code or credentials.

The Profile Engine is the only component allowed to apply composed profile changes. Automation records must be scoped by user and account.

### Photo Grid drafts and tiles (planned)

The future Photo Grid schema must keep each draft and publishing job scoped to both user_id and account_id, with composite ownership constraints matching the existing account model. The conceptual records are:

- **photo_grid_drafts:** draft ID, user/account ownership, grid columns and rows, tile count, state, creation/expiry timestamps, and replacement mode.
- **photo_grid_tiles:** draft ID, tile ordinal and filename, private file reference, content hash, Telegram random_id, returned Story ID, publication state, Story expiry, and profile-pinning verification state.
- **photo_grid_jobs** (or equivalent durable job state): operation type (publish_replace or delete_all), current stage, previous Story IDs targeted for replacement, retry metadata, and completion/error timestamps.

These are design-level entities, not existing tables. Add them only in a new migration; never edit migrations already applied. Store image binaries in a private persistent filesystem directory, not SQLite or the repository. SQLite stores only metadata and private file references. Remove temporary source, preview, and tile files after completion/cancellation and expire abandoned drafts. A missing file after restart must pause the job rather than silently skip a tile or delete previous Stories.

Every query and callback must verify the draft's user_id, account_id, and active access state. A draft ID is an opaque reference, not authorization. Store each tile's random_id before sending so recovery can reconcile updateStoryID and avoid duplicate uploads. Persist the previous Story IDs and new Story IDs separately so replacement can never delete a tile from its own new grid.

A replacement job must not delete previous pinned/archive Stories until all new tile IDs are visible through stories.getPinnedStories. If active Story capacity or weekly/monthly limits delay publication, persist the waiting state. The separate delete-all job must snapshot and de-duplicate active, profile-pinned, and archived Story IDs before deleting them, then verify the lists again. Story Album definitions are not included in the Story-item delete-all operation.

### auth_challenges

Stores only authentication metadata:
- challenge UUID and user/account ownership;
- SHA-256 hash of the high-entropy browser-link token;
- optional hash of the browser-session token;
- state, attempt count and timestamps.

Phone number, login code, phone_code_hash, password, temporary Telethon client and plaintext StringSession must not be stored in this table.

### profile_snapshots

Target table for safe Restore:
- user_id and account_id;
- original first name, last name and Bio captured before the first automated change;
- last values applied by TimePulse;
- timestamps and snapshot version.

Restore reads the current Telegram profile and restores a field only if its current value still matches the last value applied by TimePulse. If the user manually changed that field, leave it unchanged.

### profile_activity

Target table for user-scoped Reports:
- user_id and account_id;
- feature/action identifier;
- sanitized result and error code;
- execution timestamp.

A user can read only their own activity. Do not store login credentials, raw session material or sensitive exception payloads.

### schema_migrations

Stores migration version, migration name and UTC application timestamp. Never edit a migration that may already have been applied. Add a new migration for the approval-state changes and profile automation schema.

## Approval and capacity rules

- A private /start creates or resolves a pending member record.
- A pending member cannot connect an account, access settings or start automation.
- Only the configured owner may approve or reject a request.
- Before approval, count regular users whose access_status is approved.
- The limit is five approved regular users. The owner is excluded.
- The count and state change must happen in one write transaction so two simultaneous approvals cannot exceed the limit.
- Pending and blocked users do not occupy a slot.
- Blocking a user frees the slot. Keep their encrypted session and data unless the owner explicitly requests account disconnection through a separate supported flow.
- Re-approval does not automatically restart paused automation; the user can enable it again.
- Do not expose registration toggles, configurable member caps, subscription tiers or plan tables in the target product.

The existing platform_settings table from the earlier registration-cap implementation may remain in an already migrated database for compatibility, but the target approval flow does not use it to configure capacity. The initial maximum is a simple application constant of five.

## Ownership rules

- Every account belongs to one users.id.
- Every service, automation, snapshot and activity record references both the owner and account.
- User-facing queries require the resolved user ID.
- Only approved users can access their account, automations, snapshots or reports.
- Owner approval callbacks verify the configured owner identity on every action.
- Authentication verifies the shared contact and final MTProto identity against the same stored Telegram user ID.
- Session encryption binds ciphertext to both internal user ID and account ID.
- The owner bootstrap must refuse implicit reassignment.

## Authentication and restart behavior

Phone number, phone_code_hash, temporary Telethon client, login code and 2FA password remain in memory only. Pending login challenges do not survive restart. If Telegram has accepted sign-in but identity verification has not completed, keep only an encrypted recovery session in revocation_pending and attempt safe remote cleanup on startup.

Restore active Telegram sessions only for users whose access is approved. A blocked or pending user must not regain bot or automation access through session restoration.

## Backups

The database stores encrypted account sessions and remains sensitive. Use SQLite's online backup API or a controlled shutdown/checkpoint, not a naive copy of only the main database file during writes. Keep the session encryption key separate from the database and its backups. Losing that key makes saved sessions unrecoverable.

A database restore is an operator procedure. Keep the matching encryption key and key ID. A restore drill must be completed on the actual hosting provider before relying on backups.
