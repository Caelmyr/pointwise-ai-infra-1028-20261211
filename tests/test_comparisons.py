from blindrank.ballots.contracts import PairKey
from blindrank.comparisons.contracts import Scan
from blindrank.comparisons.service import group_coverage, receipt_changes, snapshot
from review_case import ReviewCase, fixtures


class TestComparisons(ReviewCase):
    def test_mismatched_prompt_cannot_supply_vote(self):
        self.docket.upload([self.row(prompt="previous")])
        output = snapshot(self.docket, Scan(18))
        self.assertEqual(output.discarded["jade"]["incompatible-ballot"], 1)
        self.assertNotIn("jade", output.admitted)

    def test_historical_version_does_not_join_current_pair(self):
        self.docket.upload([self.row(pair=PairKey("jade", 2))])
        output = snapshot(self.docket, Scan(18))
        self.assertEqual(output.discarded["jade"]["version"], 1)
        self.assertNotIn("jade", output.admitted)

    def test_display_order_and_winner_use_stable_candidate_keys(self):
        self.docket.upload(self.ballots)
        first, other = snapshot(self.docket, Scan(18)).admitted["opal"]
        self.assertEqual(first.orientation, "catalog")
        self.assertEqual(other.orientation, "reversed")
        self.assertEqual(first.winner, other.winner)

    def test_unknown_gateway_is_reported_separately(self):
        self.docket.upload([self.row(judge="stray")])
        selection = snapshot(self.docket, Scan(18))
        self.assertEqual(selection.discarded["jade"]["excluded-gateway"], 1)

    def test_later_window_detects_late_new_gateway_receipt(self):
        self.docket.upload(self.ballots + fixtures("jade-next-shift"))
        early = snapshot(self.docket, Scan(18))
        later = snapshot(self.docket, Scan(30))
        delta = receipt_changes(early, later, "jade")
        self.assertEqual(delta["unchanged"], 2)
        self.assertEqual(delta["added"][0]["path"], ["beta", "r2"])
        self.assertEqual(delta["dropped"], [])

    def test_gateway_coverage_keeps_presented_orientation(self):
        self.docket.upload(self.ballots)
        paths = group_coverage(snapshot(self.docket, Scan(18)), "jade")
        self.assertEqual(
            [(row["gateway"], row["catalog"], row["reversed"]) for row in paths],
            [("alpha", 1, 0), ("alpha-mirror", 0, 1)],
        )
