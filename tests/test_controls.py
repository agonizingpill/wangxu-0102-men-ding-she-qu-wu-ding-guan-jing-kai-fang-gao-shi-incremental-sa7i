"""Permanent cancellations, exact pins, and their retained evidence."""
from tests import GateTest


class VisibilityTests(GateTest):
    def pin(self, notice="LINDEN-OPEN"):
        return self.call("pin-notice", {
            "series": "LINDEN-PUBLIC", "notice": notice, "until": "2049-02-03T17:00:00Z",
            "reason": "Public event starts at this entrance",
        }, "operator")

    def test_rollback_does_not_resurrect_terminal_series(self):
        self.edition()
        self.delta(None)
        self.publish()
        self.terminal()
        rollback = self.call("restore-edition", {
            "edition": "ROOF-03", "restore": "ROOF-01", "expected_head": "ROOF-02", "signature": "ROLL-77",
        })
        self.assertEqual(rollback["still_revoked"], ["CEDAR-PUBLIC"])
        self.assertEqual(self.find("Cedar")["total"], 0)
        self.assertEqual(self.find("Linden")["total"], 1)

    def test_terminal_can_hide_a_now_visible_hit_without_recompiling(self):
        self.assertEqual(self.find("Cedar")["hits"][0]["notice"], "CEDAR-OLD")
        self.terminal()
        review = self.find("Cedar")
        self.assertEqual(review["edition"], "ROOF-01")
        self.assertEqual(review["total"], 0)
        self.assertEqual(self.call("series-trace", {"series": "CEDAR-PUBLIC"})["actions"][0]["kind"], "cancel")

    def test_older_pin_does_not_match_replacement_wording(self):
        self.pin()
        self.wording(notice="LINDEN-NEW", series="LINDEN-PUBLIC", content="Skyline picnic and outdoor theatre")
        self.edition()
        self.delta("LINDEN-NEW", series="LINDEN-PUBLIC")
        self.publish()
        replacement = self.find("Skyline")["hits"][0]
        self.assertEqual(replacement["notice"], "LINDEN-NEW")
        self.assertFalse(replacement["pinned"])
        self.assertFalse(self.call("editor-desk")["pins"][0]["in_effect"])

    def test_pin_does_not_pull_an_unrelated_gate_into_recall(self):
        self.pin()
        self.assertEqual([hit["gate"] for hit in self.find("photography")["hits"]], ["GATE-CEDAR"])
        result = self.find("rooftop")
        self.assertEqual(result["hits"][0]["gate"], "GATE-LINDEN")
        self.assertTrue(result["hits"][0]["pinned"])

    def test_pin_lift_is_version_specific_and_audited(self):
        self.pin()
        self.reject("unpin-notice", {"series": "LINDEN-PUBLIC", "expected_notice": "LINDEN-FUTURE"}, role="operator")
        self.call("unpin-notice", {"series": "LINDEN-PUBLIC", "expected_notice": "LINDEN-OPEN"}, "operator")
        trail = self.call("series-trace", {"series": "LINDEN-PUBLIC"})["actions"]
        self.assertEqual([event["kind"] for event in trail], ["pin", "unpin"])
        self.assertFalse(any(row["pinned"] for row in self.find("rooftop")["hits"]))

    def test_revoked_series_cannot_publish_another_form_of_same_notice(self):
        self.terminal()
        with self.assertRaisesRegex(Exception, "terminally revoked"):
            self.wording()
        self.reject("pin-notice", {
            "series": "CEDAR-PUBLIC", "notice": "CEDAR-OLD", "until": "2040-02-03T17:00:00Z",
            "reason": "Try to resurrect suspended stair",
        }, role="operator")
