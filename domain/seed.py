"""Synthetic rooftop notice desk with two public entries and one signed base edition."""
from runtime.errors import BusinessError
from domain import gate_search, index_layers, notice_controls, release_calendar, roof_register

BASE = "ROOF-01"
VISIT = "2042-10-08T12:30:00Z"
PAST = "2020-01-01T00:00:00Z"
FUTURE = "2080-12-01T00:00:00Z"


def wording(conn, key, series, headline, note, *, kind="open", permits=None, starts=PAST, ends=FUTURE, people=10):
    roof_register.notice(conn, {
        "id": key, "series": series, "headline": headline, "public_note": note,
        "starts": starts, "ends": ends, "disposition": kind, "admitted": people,
        "clearance": permits,
    }, "operator")
    roof_register.review(conn, {
        "notice": key, "verdict": "approved", "proof": f"REVIEW-{key}",
        "explanation": "Front desk confirms gate wording from its handoff record",
    }, "admin")


def build(conn, code, base, changes, visible=PAST):
    release_calendar.open_draft(conn, {"edition": code, "base": base}, "admin")
    for series, notice in changes.items():
        release_calendar.change(conn, {"edition": code, "series": series, "notice": notice}, "operator")
    prepared = release_calendar.preview(conn, {"edition": code}, "admin")
    return release_calendar.sign(conn, {
        "edition": code, "expected_digest": prepared["digest"], "signature": f"SEAL-{code}",
        "visible_from": visible,
    }, "admin")


def seed(conn):
    if not conn.execute("SELECT 1 FROM index_editions WHERE code=?", (BASE,)).fetchone():
        for code, name, district, entrance, maximum in (
            ("GATE-CEDAR", "Cedar rooftop", "West terrace", "Entrance via stair C", 25),
            ("GATE-LINDEN", "Linden rooftop", "East terrace", "Entrance via lift A", 30),
        ):
            roof_register.add_gate(conn, {
                "code": code, "venue": name, "neighborhood": district, "entrance": entrance, "limit": maximum,
            }, "admin")
            roof_register.clearance(conn, {
                "ref": f"PASS-{code}", "gate": code, "starts": PAST, "ends": FUTURE, "people": maximum,
                "attestation": f"RECEIPT-{code}",
            }, "admin")
        for key, gate in (("CEDAR-PUBLIC", "GATE-CEDAR"), ("LINDEN-PUBLIC", "GATE-LINDEN")):
            roof_register.series(conn, {"series": key, "gate": gate}, "admin")
        wording(conn, "CEDAR-OLD", "CEDAR-PUBLIC", "Cedar rooftop afternoon",
                "Terrace garden photography and street overlook", permits="PASS-GATE-CEDAR")
        wording(conn, "LINDEN-OPEN", "LINDEN-PUBLIC", "Linden rooftop afternoon",
                "Terrace skyline flower garden and sketch benches", permits="PASS-GATE-LINDEN")
        build(conn, BASE, None, {"CEDAR-PUBLIC": "CEDAR-OLD", "LINDEN-PUBLIC": "LINDEN-OPEN"})
    return {"initial_public_index": BASE}


def demo(conn):
    body = {"gate": "GATE-CEDAR", "at": VISIT}
    original = gate_search.answer(conn, body, "viewer")
    wording(conn, "CEDAR-CLOSE", "CEDAR-PUBLIC", "Cedar rooftop suspended",
            "Gate briefing cancelled for a simulated repair", kind="closed", permits=None, people=0)
    scheduled = build(conn, "ROOF-02", BASE, {"CEDAR-PUBLIC": "CEDAR-CLOSE"}, "2040-01-02T08:00:00Z")
    embargoed = gate_search.answer(conn, body, "viewer")
    release_calendar.activate_due(conn, "2040-01-02T08:00:00.000000Z")
    closed = gate_search.answer(conn, body, "viewer")
    notice_controls.terminate(conn, {
        "series": "CEDAR-PUBLIC", "ticket": "EMERGENCY-9", "reason": "Series no longer endorsed by terrace steward",
    }, "admin")
    try:
        notice_controls.pin(conn, {
            "series": "CEDAR-PUBLIC", "notice": "CEDAR-CLOSE", "until": "2049-01-01T00:00:00Z",
            "reason": "Sticky obsolete editorial annotation",
        }, "operator")
    except BusinessError as exc:
        hold = str(exc)
    else:
        raise RuntimeError("Cancelled series remained eligible for pinning")
    rolled = release_calendar.rollback(conn, {
        "edition": "ROOF-03", "restore": BASE, "expected_head": "ROOF-02", "signature": "SEAL-BACK-9",
    }, "admin")
    visible = index_layers.edition_result(conn, {"edition": "ROOF-03"}, "operator")
    return {
        "original": original, "scheduled": scheduled["edition"]["status"], "visible_before_schedule": embargoed["edition"],
        "current_closure": closed, "pin_not_allowed": hold, "rollback": rolled["edition"]["code"],
        "restored_entries": visible["effective_notices"], "cancelled_after_rollback": gate_search.answer(conn, body, "viewer"),
    }
