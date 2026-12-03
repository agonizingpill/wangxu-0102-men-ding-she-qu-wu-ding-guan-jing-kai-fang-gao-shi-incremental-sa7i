CREATE TABLE roof_gates (
    code TEXT PRIMARY KEY,
    venue TEXT NOT NULL,
    neighborhood TEXT NOT NULL,
    entrance TEXT NOT NULL,
    occupancy_limit INTEGER NOT NULL CHECK(occupancy_limit BETWEEN 1 AND 1000)
);
CREATE TABLE entry_clearances (
    ref TEXT PRIMARY KEY,
    gate TEXT NOT NULL REFERENCES roof_gates(code),
    starts TEXT NOT NULL,
    ends TEXT NOT NULL CHECK(ends>starts),
    people INTEGER NOT NULL CHECK(people>0),
    attestation TEXT NOT NULL UNIQUE
);
CREATE TABLE notice_series (
    code TEXT PRIMARY KEY,
    gate TEXT NOT NULL REFERENCES roof_gates(code)
);
CREATE TABLE gate_notices (
    id TEXT PRIMARY KEY,
    series TEXT NOT NULL REFERENCES notice_series(code),
    headline TEXT NOT NULL,
    public_note TEXT NOT NULL,
    schedule_start TEXT NOT NULL,
    schedule_end TEXT NOT NULL CHECK(schedule_end>schedule_start),
    disposition TEXT NOT NULL CHECK(disposition IN ('open','closed')),
    admitted INTEGER NOT NULL CHECK(admitted>=0),
    clearance TEXT REFERENCES entry_clearances(ref),
    authored_by TEXT NOT NULL,
    CHECK((disposition='open')=(clearance IS NOT NULL)),
    CHECK((disposition='open')=(admitted>0))
);
CREATE TABLE content_reviews (
    notice TEXT PRIMARY KEY REFERENCES gate_notices(id),
    verdict TEXT NOT NULL CHECK(verdict IN ('approved','rejected')),
    proof_ref TEXT NOT NULL UNIQUE,
    explanation TEXT NOT NULL,
    checked_by TEXT NOT NULL
);
