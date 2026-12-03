"""Maintain physical rooftop entry notices and their independent clearance evidence."""
from runtime.errors import BusinessError

from domain import gate_types as types


def gate(conn, key):
    row = conn.execute("SELECT * FROM roof_gates WHERE code=?", (key,)).fetchone()
    if row is None:
        raise BusinessError("Rooftop gate missing", 404)
    return row


def add_gate(conn, body, _role):
    types.shape(body, {"code", "venue", "neighborhood", "entrance", "limit"})
    code = types.code(body["code"])
    conn.execute(
        "INSERT INTO roof_gates VALUES (?,?,?,?,?)",
        (code, types.text(body["venue"], "venue"), types.text(body["neighborhood"], "neighborhood"),
         types.text(body["entrance"], "entrance", 4), types.count(body["limit"], "limit", 1, 1000)),
    )
    return dict(gate(conn, code))


def clearance(conn, body, _role):
    types.shape(body, {"ref", "gate", "starts", "ends", "people", "attestation"})
    gate_code = types.code(body["gate"], "gate")
    record = gate(conn, gate_code)
    start, end = types.utc_args(body, "starts", "ends")
    limit = types.count(body["people"], "people", 1, record["occupancy_limit"])
    key = types.code(body["ref"], "ref")
    witness = types.code(body["attestation"], "attestation")
    conn.execute("INSERT INTO entry_clearances VALUES (?,?,?,?,?,?)", (key, gate_code, start, end, limit, witness))
    return {"ref": key, "gate": gate_code, "starts": start, "ends": end, "people": limit}


def series(conn, body, _role):
    types.shape(body, {"series", "gate"})
    key = types.code(body["series"], "series")
    gate_key = types.code(body["gate"], "gate")
    gate(conn, gate_key)
    conn.execute("INSERT INTO notice_series VALUES (?,?)", (key, gate_key))
    return {"series": key, "gate": gate_key}


def ensure_clearance(conn, key, gate_code, start, end, people):
    permit = conn.execute("SELECT * FROM entry_clearances WHERE ref=?", (key,)).fetchone()
    if permit is None or permit["gate"] != gate_code:
        raise BusinessError("Opening language needs the clearance for this physical gate")
    if start < permit["starts"] or end > permit["ends"]:
        raise BusinessError("Published opening extends beyond the witnessed roof inspection")
    if people > permit["people"]:
        raise BusinessError("Visitor count exceeds the inspected entry limit")


def notice(conn, body, role):
    types.shape(body, {"id", "series", "headline", "public_note", "starts", "ends", "disposition",
                       "admitted", "clearance"})
    key = types.code(body["id"], "id")
    handle = types.code(body["series"], "series")
    parent = conn.execute("SELECT * FROM notice_series WHERE code=?", (handle,)).fetchone()
    if parent is None:
        raise BusinessError("Open a registered notice series first", 404)
    if conn.execute("SELECT 1 FROM terminal_notices WHERE series=?", (handle,)).fetchone():
        raise BusinessError("A terminally revoked series cannot receive another notice")
    title = types.text(body["headline"], "headline", 5, 100)
    note = types.text(body["public_note"], "public_note", 8, 400)
    starts, ends = types.utc_args(body, "starts", "ends")
    kind = types.choice(body["disposition"], "disposition", {"open", "closed"})
    people = types.count(body["admitted"], "admitted", 0, 1000)
    permit = body["clearance"]
    if kind == "open":
        if people == 0:
            raise BusinessError("An open gate must have an admitted visitor count")
        ensure_clearance(conn, types.code(permit, "clearance"), parent["gate"], starts, ends, people)
    elif people or permit is not None:
        raise BusinessError("Closed gates cannot carry entry permission or a positive visitor count")
    conn.execute("INSERT INTO gate_notices VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (key, handle, title, note, starts, ends, kind, people, permit, role))
    return dict(types.notice_ref(conn, key))


def review(conn, body, role):
    types.shape(body, {"notice", "verdict", "proof", "explanation"})
    key = types.code(body["notice"], "notice")
    row = types.notice_ref(conn, key)
    if row["authored_by"] == role:
        raise BusinessError("A second desk checks the original gate wording")
    if row["verdict"] is not None:
        raise BusinessError("This wording has a final decision; use a successor notice")
    verdict = types.choice(body["verdict"], "verdict", {"approved", "rejected"})
    proof = types.code(body["proof"], "proof")
    memo = types.text(body["explanation"], "explanation", 8, 200)
    conn.execute("INSERT INTO content_reviews VALUES (?,?,?,?,?)", (key, verdict, proof, memo, role))
    return dict(types.notice_ref(conn, key))


def door_ledger(conn, body, _role):
    types.shape(body, {"gate"})
    key = types.code(body["gate"], "gate")
    physical = gate(conn, key)
    check = conn.execute(
        "SELECT ref,starts,ends,people,attestation FROM entry_clearances WHERE gate=? ORDER BY starts,ref", (key,),
    ).fetchall()
    notices = conn.execute(
        "SELECT n.id,n.series,n.headline,n.schedule_start,n.schedule_end,n.disposition,r.verdict "
        "FROM gate_notices n JOIN notice_series s ON n.series=s.code "
        "LEFT JOIN content_reviews r ON n.id=r.notice WHERE s.gate=? ORDER BY n.rowid DESC",
        (key,),
    ).fetchall()
    return {"gate": dict(physical), "clearances": [dict(row) for row in check], "notices": [dict(row) for row in notices]}
