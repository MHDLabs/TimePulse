CREATE TABLE platform_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    registration_enabled INTEGER NOT NULL DEFAULT 1 CHECK (registration_enabled IN (0, 1)),
    max_members INTEGER CHECK (max_members IS NULL OR max_members > 0),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO platform_settings (id, registration_enabled, max_members)
VALUES (1, 1, NULL);
