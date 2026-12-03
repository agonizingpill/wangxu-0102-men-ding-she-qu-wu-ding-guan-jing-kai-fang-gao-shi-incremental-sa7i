"""Publication-correct BM25 matches and operational gate answers."""
from tests import GateTest, FUTURE, VISIT


class SearchTests(GateTest):
    def test_bm25_matches_chosen_gate_and_explains_distinct_terms(self):
        result = self.find("photography Cedar")
        first = result["hits"][0]
        self.assertEqual(first["gate"], "GATE-CEDAR")
        self.assertEqual(first["matching_terms"], ["cedar", "photography"])
        self.assertGreater(first["score"], 0)

    def test_outside_exact_visit_upper_bound_is_not_admitted(self):
        result = self.call("public-gate-answer", {"gate": "GATE-CEDAR", "at": FUTURE}, "viewer")
        self.assertEqual(result["status"], "no_current_notice")
        self.assertEqual(result["admitted"], 0)
        self.assertIsNone(result["proof_ref"])

    def test_closed_successor_provides_clear_gate_answer(self):
        self.call("draft-wording", {
            "id": "CEDAR-CLOSED", "series": "CEDAR-PUBLIC", "headline": "Cedar rooftop closed",
            "public_note": "Stair inspection suspends opening",
            "starts": "2020-01-01T00:00:00Z", "ends": FUTURE, "disposition": "closed",
            "admitted": 0, "clearance": None,
        }, "operator")
        self.review("CEDAR-CLOSED")
        self.edition()
        self.delta("CEDAR-CLOSED")
        self.publish()
        result = self.call("public-gate-answer", {"gate": "GATE-CEDAR", "at": VISIT}, "viewer")
        self.assertEqual(result["status"], "closed")
        self.assertEqual(result["notice"], "CEDAR-CLOSED")
        self.assertEqual(result["admitted"], 0)
        self.assertEqual(result["proof_ref"], "WITNESS-CEDAR-CLOSED")

    def test_staff_preview_hidden_from_public(self):
        self.reject("proof-lookup", {"edition": "ROOF-01", "query": "roof"}, role="viewer", status=403)
        self.assertFalse(self.find("outsideword")["hits"])

    def test_other_neighborhood_filters_current_opening_roster(self):
        result = self.call("browse-openings", {"at": VISIT, "neighborhood": "East"}, "viewer")
        self.assertEqual(result["edition"], "ROOF-01")
        self.assertEqual([row["gate"] for row in result["published_gate_windows"]], ["GATE-LINDEN"])

    def test_expired_notice_not_ranked_even_when_widget_terms_match(self):
        rows = self.find("rooftop", visit_at="2090-03-01T11:00:00Z")
        self.assertEqual(rows["total"], 0)
        self.assertEqual(rows["nolonger_applicable"], 2)
        self.assertEqual(rows["indexed_documents"], 2)

    def test_cjk_tokens_preserve_group_and_bigram_matches(self):
        self.wording(content="城市屋顶观景采用安全楼梯准入")
        self.edition()
        self.delta("CEDAR-NEW")
        self.publish()
        response = self.find("屋顶观景")
        self.assertEqual(response["hits"][0]["notice"], "CEDAR-NEW")
        self.assertIn("屋顶", response["hits"][0]["matching_terms"])
