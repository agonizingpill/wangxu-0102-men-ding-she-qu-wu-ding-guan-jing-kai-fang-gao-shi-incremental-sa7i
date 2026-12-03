"""Preserve irreversible cancellation and short-lived, version-specific front desk pins."""
from runtime.errors import BusinessError

from domain import gate_types as types, index_layers, release_calendar


def terminations(conn):
    return {
        r["series"]: dict(r) for r in conn.execute("SELECT * FROM terminal_notices ORDER BY series")
    }


def attest(conn, series, kind, notice, source, role, when):
    conn.execute(
        "INSERT INTO visibility_events(series,kind,notice,source,happened_at,actor) VALUES (?,?,?,?,?,?)",
        (series, kind, notice, source, when, role),
    )


def terminate(conn, body, role):
    types.shape(body, {"series", "ticket", "reason"})
    code = types.code(body["series"], "series")
    ticket = types.code(body["ticket"], "ticket")
    explanation = types.text(body["reason"], "reason", minimum=8, maximum=200)
    if not conn.execute("SELECT 1 FROM notice_series WHERE code=?", (code,)).fetchone():
        raise BusinessError("No such notice series for terminal cancellation", 404)
    if code in terminations(conn):
        raise BusinessError("The notice series already has a terminal cancellation")
    now = types.now()
    conn.execute("INSERT INTO terminal_notices VALUES(?,?,?,?,?)", (code, ticket, explanation, now, role))
    attest(conn, code, "cancel", None, ticket, role, now)
    return terminations(conn)[code]


def pinned(conn, as_of):
    return {
        row["series"]: dict(row) for row in conn.execute(
            "SELECT * FROM notice_pins WHERE pin_until>? ORDER BY series", (as_of,),
        )
    }


def pin(conn, body, role):
    types.shape(body, {"series", "notice", "until", "reason"})
    series = types.code(body["series"], "series")
    candidate = types.code(body["notice"], "notice")
    until = types.time(body["until"], "until")
    now = types.now()
    if until <= now:
        raise BusinessError("Pin expiry must be in the future")
    if series in terminations(conn):
        raise BusinessError("A revoked notice cannot be pinned")
    release_calendar.activate_due(conn)
    index = index_layers.live(conn)
    current = index_layers.effective(conn, index["code"]).get(series) if index is not None else None
    if current is None or current.notice != candidate:
        raise BusinessError("Pin only the currently visible notice version")
    reason = types.text(body["reason"], "reason", 5, 100)
    conn.execute(
        "INSERT INTO notice_pins(series,notice,pin_until,reason,pinned_by) VALUES (?,?,?,?,?) "
        "ON CONFLICT(series) DO UPDATE SET notice=excluded.notice,pin_until=excluded.pin_until,"
        "reason=excluded.reason,pinned_by=excluded.pinned_by",
        (series, candidate, until, reason, role),
    )
    attest(conn, series, "pin", candidate, reason, role, now)
    return pinned(conn, now)[series]


def unpin(conn, body, role):
    types.shape(body, {"series", "expected_notice"})
    code = types.code(body["series"], "series")
    acquired = types.code(body["expected_notice"], "expected_notice")
    pin = conn.execute("SELECT * FROM notice_pins WHERE series=?", (code,)).fetchone()
    if pin is None or pin["notice"] != acquired:
        raise BusinessError("Pin was removed or now points to a different version")
    conn.execute("DELETE FROM notice_pins WHERE series=?", (code,))
    attest(conn, code, "unpin", acquired, "Editorial pin lifted", role, types.now())
    return {"series": code, "notice": acquired, "pinned": False}


def effective_controls(conn, body, _role):
    types.shape(body, set())
    now = types.now()
    release_calendar.activate_due(conn, now)
    current = index_layers.live(conn)
    mapping = index_layers.effective(conn, current["code"]) if current else {}
    cancelled = terminations(conn)
    pinned_rows = []
    for key, control in pinned(conn, now).items():
        actual = mapping.get(key)
        active = actual is not None and actual.notice == control["notice"] and key not in cancelled
        pinned_rows.append({**control, "in_effect": active})
    rows = conn.execute(
        "SELECT r.*,e.kind,e.status FROM publication_events r JOIN index_editions e ON r.edition=e.code "
        "ORDER BY r.sequence DESC LIMIT 30"
    ).fetchall()
    return {"live": current["code"] if current else None, "pins": pinned_rows,
            "terminal": list(cancelled.values()), "publication_history": [dict(row) for row in rows]}


def series_trace(conn, body, _role):
    types.shape(body, {"series"})
    code = types.code(body["series"], "series")
    row = conn.execute("SELECT * FROM notice_series WHERE code=?", (code,)).fetchone()
    if row is None:
        raise BusinessError("Notice series not registered", 404)
    history = conn.execute(
        "SELECT kind,notice,source,happened_at,actor FROM visibility_events WHERE series=? ORDER BY sequence",
        (code,),
    ).fetchall()
    editions = conn.execute(
        "SELECT e.code,e.status,e.visible_from,c.replacement FROM index_editions e JOIN entry_changes c "
        "ON e.code=c.edition WHERE c.series=? AND e.digest IS NOT NULL ORDER BY e.rowid", (code,),
    ).fetchall()
    return {
        "series": dict(row), "actions": [dict(event) for event in history],
        "signed_editions": [dict(value) for value in editions], "revoked": code in terminations(conn),
    }
