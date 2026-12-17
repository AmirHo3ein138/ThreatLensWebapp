-- Anonymous browser IDs and login tokens are stored as SHA-256 digests.
CREATE TABLE users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE sessions (
    digest TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);
CREATE INDEX session_expiry ON sessions(expires_at);

CREATE TABLE guests (
    digest TEXT PRIMARY KEY,
    used INTEGER NOT NULL DEFAULT 0 CHECK (used BETWEEN 0 AND 3)
);
-- Old scans have no verifiable owner. Keep them inaccessible to web clients.
ALTER TABLE scans ADD COLUMN owner TEXT;
CREATE INDEX scans_by_owner ON scans(owner, submitted_at DESC, id DESC);

CREATE TABLE inputs (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('asset','apn','internal','critical','cloud','ioc')),
    value TEXT NOT NULL,
    label TEXT NOT NULL,
    notes TEXT NOT NULL,
    protect INTEGER NOT NULL,
    external_lookup INTEGER NOT NULL,
    country_code TEXT NOT NULL,
    isp TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (user_id, kind, value)
);
CREATE UNIQUE INDEX one_organization_rule ON inputs(user_id, value)
    WHERE kind NOT IN ('cloud','ioc');
