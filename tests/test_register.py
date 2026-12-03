"""Gate physical evidence, legal notice shape and editorial review."""
from tests import GateTest, PAST, FUTURE


class RegisterTests(GateTest):
    def example(self, **differences):
        return {
            "id": "NOTICE-TEST", "series": "CEDAR-PUBLIC", "headline": "Cedar rooftop late entrance",
            "public_note": "Proceed via the guarded cedar stair",
            "starts": PAST, "ends": FUTURE, "admitted": 10, "disposition": "open",
            "clearance": "PASS-GATE-CEDAR", **differences,
        }

    def test_clearance_must_belong_to_physical_gate(self):
        detail = self.reject("draft-wording", self.example(clearance="PASS-GATE-LINDEN"), role="operator")
        self.assertIn("this physical gate", detail)
        self.assertEqual(len(self.call("gate-ledger", {"gate": "GATE-CEDAR"})["notices"]), 1)

    def test_notice_end_cannot_outlive_inspected_period(self):
        detail = self.reject("draft-wording", self.example(ends="2081-01-01T22:00:00Z"), role="operator")
        self.assertIn("roof inspection", detail)
        self.assertIsNone(self.call("gate-ledger", {"gate": "GATE-CEDAR"})["notices"][0].get("clearance"))

    def test_signed_occupancy_must_not_be_exceeded(self):
        detail = self.reject("draft-wording", self.example(admitted=26), role="operator")
        self.assertIn("entry limit", detail)
        item = self.call("draft-wording", self.example(admitted=25), "operator")
        self.assertEqual(item["admitted"], 25)
        self.assertIsNone(item["verdict"])

    def test_closed_gate_has_no_positive_admission(self):
        self.reject("draft-wording", self.example(disposition="closed"), role="operator")
        item = self.call("draft-wording", self.example(disposition="closed", admitted=0, clearance=None), "operator")
        self.assertEqual(item["disposition"], "closed")
        self.assertEqual(item["admitted"], 0)

    def test_duplicate_review_cannot_overwrite_disagreement(self):
        entry = self.wording(signed=False)
        reviewed = self.review(entry["id"], "rejected")
        self.assertEqual(reviewed["verdict"], "rejected")
        self.reject("check-wording", {
            "notice": entry["id"], "verdict": "approved", "proof": "SECOND-PROOF",
            "explanation": "Try to override denied wording",
        })

    def test_local_date_needs_explicit_offset_and_equivalent_utc(self):
        naive = self.example(starts="2020-01-02T13:00:00")
        self.reject("draft-wording", naive, role="operator", status=422)
        recorded = self.call("draft-wording", {**naive, "starts": "2020-01-02T13:00:00+08:00"}, "operator")
        self.assertEqual(recorded["schedule_start"], "2020-01-02T05:00:00.000000Z")
