-- Independent from history ownership. Existing scans have no recorded peer.
CREATE TABLE guest_ips (
    digest TEXT PRIMARY KEY NOT NULL,
    used INTEGER NOT NULL CHECK (used BETWEEN 1 AND 3)
);
