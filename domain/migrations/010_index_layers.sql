CREATE TABLE index_editions (
    code TEXT PRIMARY KEY,
    inherits_from TEXT REFERENCES index_editions(code),
    expected_head TEXT REFERENCES index_editions(code),
    kind TEXT NOT NULL CHECK(kind IN ('regular','rollback')),
    status TEXT NOT NULL CHECK(status IN ('draft','scheduled','live','archived','stale')),
    visible_from TEXT,
    signature TEXT UNIQUE,
    digest TEXT,
    CHECK((status='draft')=(digest IS NULL))
);
CREATE UNIQUE INDEX only_live_index ON index_editions(status) WHERE status='live';
CREATE TABLE entry_changes (
    edition TEXT NOT NULL REFERENCES index_editions(code),
    series TEXT NOT NULL REFERENCES notice_series(code),
    replacement TEXT REFERENCES gate_notices(id),
    PRIMARY KEY(edition,series)
);
CREATE TABLE edition_terms (
    edition TEXT NOT NULL,
    series TEXT NOT NULL,
    term TEXT NOT NULL,
    frequency INTEGER NOT NULL CHECK(frequency>0),
    PRIMARY KEY(edition,series,term),
    FOREIGN KEY(edition,series) REFERENCES entry_changes(edition,series)
);
CREATE INDEX signals_by_term ON edition_terms(edition,term);
CREATE TABLE indexed_lengths (
    edition TEXT NOT NULL,
    series TEXT NOT NULL,
    word_count INTEGER NOT NULL CHECK(word_count>0),
    PRIMARY KEY(edition,series),
    FOREIGN KEY(edition,series) REFERENCES entry_changes(edition,series)
);
CREATE TABLE publication_events (
    sequence INTEGER PRIMARY KEY,
    edition TEXT NOT NULL REFERENCES index_editions(code),
    action TEXT NOT NULL CHECK(action IN ('publish','activate','stale','rollback')),
    digest TEXT NOT NULL CHECK(length(digest)=64),
    actor TEXT NOT NULL,
    happened_at TEXT NOT NULL
);
