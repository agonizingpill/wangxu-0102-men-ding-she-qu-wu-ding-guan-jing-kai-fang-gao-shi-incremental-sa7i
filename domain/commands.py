"""Register the public gate desk and editor's index tools."""
from domain import gate_search, index_layers, notice_controls, release_calendar, roof_register

EVERYONE = {"admin", "operator", "viewer"}
STAFF = {"admin", "operator"}
ADMIN = {"admin"}
OP = {"operator"}

OPERATIONS = {
    "register-gate": (roof_register.add_gate, ADMIN),
    "witness-clearance": (roof_register.clearance, ADMIN),
    "open-series": (roof_register.series, STAFF),
    "draft-wording": (roof_register.notice, OP),
    "check-wording": (roof_register.review, ADMIN),
    "gate-ledger": (roof_register.door_ledger, STAFF),
    "open-edition": (release_calendar.open_draft, STAFF),
    "change-index": (release_calendar.change, STAFF),
    "preview-edition": (release_calendar.preview, STAFF),
    "sign-edition": (release_calendar.sign, ADMIN),
    "inspect-edition": (index_layers.edition_result, STAFF),
    "restore-edition": (release_calendar.rollback, ADMIN),
    "cancel-series": (notice_controls.terminate, ADMIN),
    "pin-notice": (notice_controls.pin, STAFF),
    "unpin-notice": (notice_controls.unpin, STAFF),
    "editor-desk": (notice_controls.effective_controls, STAFF),
    "series-trace": (notice_controls.series_trace, STAFF),
    "find-gate-notice": (gate_search.public_search, EVERYONE),
    "proof-lookup": (gate_search.proof_search, STAFF),
    "public-gate-answer": (gate_search.answer, EVERYONE),
    "browse-openings": (gate_search.openings, EVERYONE),
}

NO_REPLAY = {"find-gate-notice", "public-gate-answer", "proof-lookup", "preview-edition",
             "inspect-edition", "gate-ledger", "editor-desk", "series-trace", "browse-openings"}


def worker_once(conn):
    return release_calendar.activate_due(conn)
