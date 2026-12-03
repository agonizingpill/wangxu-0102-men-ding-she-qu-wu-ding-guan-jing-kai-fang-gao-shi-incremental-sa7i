"""Named notice ownership and immutable version-local sparse postings."""
from tests import GateTest


class LayerTests(GateTest):
    def test_delta_postings_only_touch_changed_series(self):
        self.wording()
        self.edition()
        self.delta("CEDAR-NEW")
        release = self.publish()
        self.assertEqual(release["index_delta"]["new_documents"], 1)
        view = self.call("inspect-edition", {"edition": "ROOF-02"}, "operator")
        self.assertEqual(view["effective_notices"], {"CEDAR-PUBLIC": "CEDAR-NEW", "LINDEN-PUBLIC": "LINDEN-OPEN"})
        result = self.find("sketch")
        self.assertEqual(result["hits"][0]["indexed_in"], "ROOF-01")

    def test_drop_change_does_not_rewrite_parent_posting(self):
        self.edition()
        self.delta(None)
        self.publish()
        view = self.call("inspect-edition", {"edition": "ROOF-02"}, "operator")
        prior = self.call("inspect-edition", {"edition": "ROOF-01"}, "operator")
        self.assertEqual(view["own_documents"], 0)
        self.assertNotIn("CEDAR-PUBLIC", view["effective_notices"])
        self.assertEqual(prior["effective_notices"]["CEDAR-PUBLIC"], "CEDAR-OLD")

    def test_same_series_is_checked_even_if_notice_already_approved(self):
        self.edition()
        self.reject("change-index", {"edition": "ROOF-02", "series": "CEDAR-PUBLIC",
                                     "notice": "LINDEN-OPEN"}, role="operator")
        self.assertEqual(self.call("preview-edition", {"edition": "ROOF-02"})["manifest"]["changes"], [])

    def test_unreviewed_wording_is_not_a_draft_posting(self):
        self.wording(signed=False)
        self.edition()
        self.reject("change-index", {"edition": "ROOF-02", "series": "CEDAR-PUBLIC",
                                     "notice": "CEDAR-NEW"}, role="operator")
        self.review("CEDAR-NEW")
        self.assertEqual(self.delta("CEDAR-NEW")["notice"], "CEDAR-NEW")

    def test_proof_search_reads_uncompiled_delta_without_switching_public(self):
        self.wording(content="Unseen cypress lookout")
        self.edition()
        self.delta("CEDAR-NEW")
        proof = self.call("proof-lookup", {"edition": "ROOF-02", "query": "cypress"}, "operator")
        self.assertEqual(proof["hits"][0]["notice"], "CEDAR-NEW")
        self.assertEqual(proof["visibility"], "draft")
        self.assertEqual(self.find("cypress")["total"], 0)
        self.assertEqual(self.find("cypress")["edition"], "ROOF-01")

    def test_nested_deltas_follow_owner_of_latest_doc(self):
        self.wording()
        self.edition()
        self.delta("CEDAR-NEW")
        self.publish()
        self.edition("ROOF-03", "ROOF-02")
        self.delta(None, key="ROOF-03", series="LINDEN-PUBLIC")
        self.publish("ROOF-03")
        current = self.find("fern")
        self.assertEqual(current["edition"], "ROOF-03")
        self.assertEqual(current["hits"][0]["indexed_in"], "ROOF-02")
        self.assertEqual(self.find("Linden")["total"], 0)
