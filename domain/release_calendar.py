"""Sign immutable edits and activate the reviewed edition at its due time."""
from collections import defaultdict
from hashlib import sha256

from runtime.dispatch import canonical
from runtime.errors import BusinessError
from domain import gate_types as types, index_layers


def opening_head(conn):
    row = index_layers.live(conn)
    return row["code"] if row is not None else None


def open_draft(conn, body, _role):
    types.shape(body, {"edition", "base"})
    key = types.code(body["edition"], "edition")
    base = None if body["base"] is None else types.code(body["base"], "base")
    if base != opening_head(conn):
        raise BusinessError("Draft must begin from the visible index edition", code="stale_head")
    if len(index_layers.layers(conn, base)) >= 179:
        raise BusinessError("Use a newly composed base before adding another layer")
    conn.execute(
        "INSERT INTO index_editions(code,inherits_from,expected_head,kind,status) VALUES (?,?,?,'regular','draft')",
        (key, base, base),
    )
    return dict(index_layers.load(conn, key))


def require_draft(conn, code):
    row = index_layers.load(conn, code)
    if row["status"] != "draft":
        raise BusinessError("Signed editions cannot accept another delta")
    return row


def change(conn, body, _role):
    types.shape(body, {"edition", "series", "notice"})
    key, series = (types.code(body[k], k) for k in ("edition", "series"))
    require_draft(conn, key)
    if not conn.execute("SELECT 1 FROM notice_series WHERE code=?", (series,)).fetchone():
        raise BusinessError("Delta must address a known gate series", 404)
    wording = None if body["notice"] is None else types.code(body["notice"], "notice")
    if wording is not None:
        record = types.notice_ref(conn, wording)
        if record["series"] != series or record["verdict"] != "approved":
            raise BusinessError("Only approved wording for this same gate series can be indexed")
        if conn.execute("SELECT 1 FROM terminal_notices WHERE series=?", (series,)).fetchone():
            raise BusinessError("Terminal revocation forbids reinstalling the notice")
    conn.execute(
        "INSERT INTO entry_changes(edition,series,replacement) VALUES (?,?,?) "
        "ON CONFLICT(edition,series) DO UPDATE SET replacement=excluded.replacement",
        (key, series, wording),
    )
    return {"edition": key, "series": series, "notice": wording}


def windows_conflict(conn, effective):
    intervals = defaultdict(list)
    cancelled = {row["series"] for row in conn.execute("SELECT series FROM terminal_notices")}
    for key, owner in effective.items():
        if key not in cancelled:
            row = types.notice_ref(conn, owner.notice)
            intervals[row["gate"]].append((row["schedule_start"], row["schedule_end"], row["id"]))
    for gate, rules in intervals.items():
        for first, second in zip(sorted(rules), sorted(rules)[1:]):
            if second[0] < first[1]:
                raise BusinessError(f"Overlapping public notice periods at gate {gate}: {first[2]} and {second[2]}")


def preview(conn, body, _role):
    types.shape(body, {"edition"})
    key = types.code(body["edition"], "edition")
    record = index_layers.load(conn, key)
    manifest = {"edition": key, "inherits_from": record["inherits_from"], "base": record["expected_head"],
                "changes": index_layers.entries(conn, key)}
    fingerprint = sha256(canonical(manifest).encode()).hexdigest()
    return {"manifest": manifest, "digest": fingerprint, "status": record["status"]}


def record_event(conn, edition, action, actor, when):
    conn.execute(
        "INSERT INTO publication_events(edition,action,digest,actor,happened_at) VALUES (?,?,?,?,?)",
        (edition["code"], action, edition["digest"], actor, when),
    )


def activate_due(conn, when=None):
    when = when or types.now()
    changed = []
    rows = conn.execute(
        "SELECT * FROM index_editions WHERE status='scheduled' AND visible_from<=? ORDER BY visible_from,rowid", (when,),
    ).fetchall()
    for row in rows:
        before = index_layers.live(conn)
        if row["expected_head"] != (before["code"] if before is not None else None):
            conn.execute("UPDATE index_editions SET status='stale' WHERE code=?", (row["code"],))
            record_event(conn, row, "stale", "scheduler", when)
            continue
        if before is not None:
            conn.execute("UPDATE index_editions SET status='archived' WHERE code=?", (before["code"],))
        conn.execute("UPDATE index_editions SET status='live' WHERE code=?", (row["code"],))
        record_event(conn, row, "rollback" if row["kind"] == "rollback" else "activate", "scheduler", when)
        changed.append(row["code"])
    return changed


def sign(conn, body, role):
    types.shape(body, {"edition", "expected_digest", "signature", "visible_from"})
    key = types.code(body["edition"], "edition")
    activate_due(conn)
    draft = require_draft(conn, key)
    if draft["expected_head"] != opening_head(conn):
        raise BusinessError("A newer visible index superseded this draft", code="stale_head")
    if not index_layers.entries(conn, key):
        raise BusinessError("Publish a nonempty delta for the gate index")
    review = preview(conn, {"edition": key}, role)
    if review["digest"] != body["expected_digest"]:
        raise BusinessError("The index delta changed after its editorial proof", code="stale_preview")
    planned = types.time(body["visible_from"], "visible_from")
    signature = types.code(body["signature"], "signature")
    windows_conflict(conn, index_layers.effective(conn, key))
    stats = index_layers.build_delta(conn, key)
    conn.execute("UPDATE index_editions SET status='scheduled',visible_from=?,signature=?,digest=? WHERE code=?",
                 (planned, signature, review["digest"], key))
    record_event(conn, index_layers.load(conn, key), "publish", role, types.now())
    activate_due(conn)
    return {"edition": dict(index_layers.load(conn, key)), "index_delta": stats}


def rollback(conn, body, role):
    types.shape(body, {"edition", "restore", "expected_head", "signature"})
    code = types.code(body["edition"], "edition")
    target = index_layers.load(conn, types.code(body["restore"], "restore"))
    expected = types.code(body["expected_head"], "expected_head")
    signature = types.code(body["signature"], "signature")
    activate_due(conn)
    if opening_head(conn) != expected or target["status"] != "archived":
        raise BusinessError("Rollback needs the current edition and a signed, archived target")
    conn.execute(
        "INSERT INTO index_editions(code,inherits_from,expected_head,kind,status) VALUES (?,?,?,'rollback','draft')",
        (code, target["code"], expected),
    )
    recovered = index_layers.effective(conn, target["code"])
    blocked = set(recovered) & {r["series"] for r in conn.execute("SELECT series FROM terminal_notices")}
    conn.executemany("INSERT INTO entry_changes(edition,series,replacement) VALUES (?,?,NULL)",
                     ((code, value) for value in sorted(blocked)))
    windows_conflict(conn, index_layers.effective(conn, code))
    snapshot = preview(conn, {"edition": code}, role)
    conn.execute("UPDATE index_editions SET status='scheduled',visible_from=?,signature=?,digest=? WHERE code=?",
                 (types.now(), signature, snapshot["digest"], code))
    record_event(conn, index_layers.load(conn, code), "publish", role, types.now())
    activate_due(conn)
    return {"edition": dict(index_layers.load(conn, code)), "still_revoked": sorted(blocked)}
