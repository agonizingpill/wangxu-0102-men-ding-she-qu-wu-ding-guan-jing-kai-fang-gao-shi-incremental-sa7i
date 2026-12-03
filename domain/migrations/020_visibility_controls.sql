CREATE TABLE terminal_notices (
    series TEXT PRIMARY KEY REFERENCES notice_series(code),
    ticket TEXT NOT NULL UNIQUE,
    reason TEXT NOT NULL,
    terminal_at TEXT NOT NULL,
    authorized_by TEXT NOT NULL
);
CREATE TABLE notice_pins (
    series TEXT PRIMARY KEY REFERENCES notice_series(code),
    notice TEXT NOT NULL REFERENCES gate_notices(id),
    pin_until TEXT NOT NULL,
    reason TEXT NOT NULL,
    pinned_by TEXT NOT NULL
);
CREATE TABLE visibility_events (
    sequence INTEGER PRIMARY KEY,
    series TEXT NOT NULL REFERENCES notice_series(code),
    kind TEXT NOT NULL CHECK(kind IN ('pin','unpin','cancel')),
    notice TEXT REFERENCES gate_notices(id),
    source TEXT NOT NULL,
    happened_at TEXT NOT NULL,
    actor TEXT NOT NULL
);
CREATE INDEX visibility_series_history ON visibility_events(series,sequence);
