"""Isolated SQLite rooftop desk with reusable evidence authoring commands."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app import seed
from domain import release_calendar
from domain.seed import BASE, FUTURE, PAST, VISIT
from runtime.dispatch import invoke
from runtime.errors import BusinessError
from runtime.storage import transaction


class GateTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix="roof-gate-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "gate.sqlite3"
        seed(self.path)

    def call(self, command, body=None, role="admin"):
        return invoke(command, {} if body is None else body, role, self.path)

    def reject(self, command, body, *, role="admin", code=None, status=409):
        with self.assertRaises(BusinessError) as caught:
            self.call(command, body, role)
        self.assertEqual(caught.exception.status, status)
        if code:
            self.assertEqual(caught.exception.code, code)
        return str(caught.exception)

    def wording(self, notice="CEDAR-NEW", *, series="CEDAR-PUBLIC", starts=PAST, ends=FUTURE, signed=True,
                content="Green fern climbing route and courtyard skyview", allowed=12):
        permit = "PASS-GATE-CEDAR" if "CEDAR" in series else "PASS-GATE-LINDEN"
        row = self.call("draft-wording", {
            "id": notice, "series": series, "headline": "Cedar roof walkway updated", "public_note": content,
            "starts": starts, "ends": ends, "admitted": allowed, "disposition": "open", "clearance": permit,
        }, "operator")
        if signed:
            return self.review(notice)
        return row

    def review(self, wording, verdict="approved"):
        return self.call("check-wording", {
            "notice": wording, "verdict": verdict, "proof": f"WITNESS-{wording}",
            "explanation": "Proof read against inspected stair access",
        })

    def edition(self, key="ROOF-02", base=BASE):
        return self.call("open-edition", {"edition": key, "base": base}, "operator")

    def delta(self, notice, *, key="ROOF-02", series="CEDAR-PUBLIC"):
        return self.call("change-index", {"edition": key, "series": series, "notice": notice}, "operator")

    def publish(self, key="ROOF-02", *, visible=PAST):
        proof = self.call("preview-edition", {"edition": key}, "operator")
        return self.call("sign-edition", {
            "edition": key, "expected_digest": proof["digest"], "signature": f"STAMP-{key}", "visible_from": visible,
        })

    def activate(self, when):
        with transaction(self.path) as conn:
            return release_calendar.activate_due(conn, when)

    def terminal(self, series="CEDAR-PUBLIC"):
        return self.call("cancel-series", {
            "series": series, "ticket": "HARD-CANCEL-1", "reason": "Physical gate programme permanently withdrawn",
        })

    def find(self, text, **options):
        return self.call("find-gate-notice", {"query": text, "visit_at": VISIT, **options}, "viewer")
