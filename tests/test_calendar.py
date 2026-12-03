"""Reviewed publishing, worker scheduling and incompatible gate windows."""
from tests import GateTest, VISIT

DUE = "2040-02-03T13:00:00Z"
DUE_NORMAL = "2040-02-03T13:00:00.000000Z"


class CalendarTests(GateTest):
    def test_signed_future_release_is_not_unlocked_by_future_visit_date(self):
        self.wording()
        self.edition()
        self.delta("CEDAR-NEW")
        signed = self.publish(visible=DUE)
        self.assertEqual(signed["edition"]["status"], "scheduled")
        visitor = self.call("public-gate-answer", {"gate": "GATE-CEDAR", "at": VISIT}, "viewer")
        self.assertEqual(visitor["notice"], "CEDAR-OLD")
        self.assertEqual(self.activate("2040-02-03T12:59:59.999999Z"), [])
        self.assertEqual(self.activate(DUE_NORMAL), ["ROOF-02"])
        self.assertEqual(self.call("public-gate-answer", {"gate": "GATE-CEDAR", "at": VISIT})["notice"], "CEDAR-NEW")

    def test_scheduled_release_can_lose_optimistic_head(self):
        self.wording()
        self.edition("ROOF-02")
        self.delta("CEDAR-NEW")
        self.publish(visible=DUE)
        self.edition("ROOF-03")
        self.delta(None, key="ROOF-03")
        self.publish("ROOF-03")
        self.assertEqual(self.activate(DUE_NORMAL), [])
        future = self.call("inspect-edition", {"edition": "ROOF-02"})
        self.assertEqual(future["edition"]["status"], "stale")
        self.assertEqual(self.call("editor-desk")["live"], "ROOF-03")

    def test_changed_delta_invalidates_printed_proof(self):
        self.wording()
        self.edition()
        self.delta("CEDAR-NEW")
        before = self.call("preview-edition", {"edition": "ROOF-02"})
        self.delta(None)
        self.reject("sign-edition", {
            "edition": "ROOF-02", "expected_digest": before["digest"], "signature": "STAMP-WRONG",
            "visible_from": VISIT,
        }, code="stale_preview")
        self.assertEqual(self.call("editor-desk")["live"], "ROOF-01")

    def test_same_physical_gate_cannot_give_two_answers_for_one_instant(self):
        self.call("open-series", {"series": "CEDAR-EVENT", "gate": "GATE-CEDAR"}, "operator")
        self.wording(series="CEDAR-EVENT")
        self.edition()
        self.delta("CEDAR-NEW", series="CEDAR-EVENT")
        with self.assertRaisesRegex(Exception, "Overlapping public notice"):
            self.publish()
        self.assertEqual(self.call("editor-desk")["live"], "ROOF-01")

    def test_signed_delta_cannot_be_edited(self):
        self.wording()
        self.edition()
        self.delta("CEDAR-NEW")
        self.publish(visible=DUE)
        self.reject("change-index", {"edition": "ROOF-02", "series": "CEDAR-PUBLIC", "notice": None}, role="operator")
        self.assertEqual(self.call("inspect-edition", {"edition": "ROOF-02"})["own_documents"], 1)

    def test_rollback_needs_live_head_and_archived_target(self):
        self.edition()
        self.delta(None)
        self.publish()
        self.reject("restore-edition", {
            "edition": "ROOF-03", "restore": "ROOF-01", "expected_head": "ROOF-OLD", "signature": "ROLL-32",
        })
        restored = self.call("restore-edition", {
            "edition": "ROOF-03", "restore": "ROOF-01", "expected_head": "ROOF-02", "signature": "ROLL-32",
        })
        self.assertEqual(restored["edition"]["kind"], "rollback")
        self.assertEqual(self.find("Cedar")["hits"][0]["notice"], "CEDAR-OLD")
