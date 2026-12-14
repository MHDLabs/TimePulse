CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_user_id INTEGER NOT NULL UNIQUE CHECK (telegram_user_id > 0),
    role TEXT NOT NULL CHECK (role IN ('owner', 'member')),
    status TEXT NOT NULL CHECK (status IN ('active', 'suspended', 'deleted')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX idx_users_single_owner
    ON users(role) WHERE role = 'owner' AND status != 'deleted';

CREATE TABLE telegram_accounts (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    telegram_user_id INTEGER UNIQUE CHECK (telegram_user_id IS NULL OR telegram_user_id > 0),
    status TEXT NOT NULL CHECK (
        status IN ('pending_auth', 'active', 'reauth_required', 'revocation_pending', 'revoked')
    ),
    session_ciphertext TEXT,
    session_key_id TEXT,
    session_format_version INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_connected_at TEXT,
    UNIQUE (user_id, id)
);

CREATE INDEX idx_accounts_owner_status ON telegram_accounts(user_id, status);

CREATE TABLE service_instances (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    account_id TEXT NOT NULL,
    service_key TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
    status TEXT NOT NULL CHECK (status IN ('stopped', 'running', 'paused', 'error')),
    config_json TEXT NOT NULL DEFAULT '{}',
    last_run_at TEXT,
    last_success_at TEXT,
    next_run_at TEXT,
    last_error_code TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (account_id, service_key),
    FOREIGN KEY (user_id, account_id)
        REFERENCES telegram_accounts(user_id, id) ON DELETE CASCADE
);

CREATE INDEX idx_services_due ON service_instances(enabled, next_run_at);
CREATE INDEX idx_services_owner ON service_instances(user_id, account_id);

CREATE TABLE auth_challenges (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    account_id TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    browser_session_hash TEXT UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('pending', 'completed', 'expired', 'failed', 'cancelled')),
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    redeemed_at TEXT,
    completed_at TEXT,
    FOREIGN KEY (user_id, account_id)
        REFERENCES telegram_accounts(user_id, id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX idx_one_pending_challenge_per_user
    ON auth_challenges(user_id) WHERE status = 'pending';
CREATE INDEX idx_auth_challenge_expiry ON auth_challenges(status, expires_at);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL
);
