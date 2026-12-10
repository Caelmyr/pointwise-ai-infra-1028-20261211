from blindrank.agreement.contracts import VoteCounts
from blindrank.agreement.service import explain, report
from blindrank.comparisons.contracts import Scan
from review_case import ReviewCase


class TestAgreement(ReviewCase):
    def test_empty_evaluation_has_undefined_share(self):
        result = report(self.docket, Scan(18))
        self.assertIsNone(result["comparisons"][0]["votes"]["first_share"])
        self.assertIsNone(result["comparisons"][0]["votes"]["decision"])

    def test_raw_tally_matches_crossed_display_order(self):
        self.docket.upload(self.ballots)
        result = report(self.docket, Scan(18))
        for row in result["comparisons"]:
            self.assertEqual(row["votes"]["candidates"], {"a": 2, "b": 0})
            self.assertEqual(row["votes"]["decision"], "a")

    def test_tied_canonical_counts_have_no_default_winner(self):
        self.docket.upload([self.row(), self.row(1, choice="left")])
        result = report(self.docket, Scan(18))
        self.assertEqual(
            result["comparisons"][0]["votes"]["first_share"],
            {"numerator": 1, "denominator": 2},
        )
        self.assertIsNone(result["comparisons"][0]["votes"]["decision"])

    def test_merging_order_preserves_exact_total(self):
        first = VoteCounts().step("first")
        second = VoteCounts().step("second").step("second")
        third = VoteCounts().step("skip")
        self.assertEqual(
            first.combine(second).combine(third), third.combine(first).combine(second)
        )
        self.assertEqual(first.combine(second).combine(third).participants, 4)

    def test_workbench_history_exposes_orientation_counts(self):
        self.docket.upload(self.ballots)
        details = explain(self.docket, Scan(18), "opal")
        rows = details["orientation_tallies"]
        self.assertEqual(rows["catalog"]["candidates"], {"a": 1, "b": 0})
        self.assertEqual(rows["reversed"]["candidates"], {"a": 1, "b": 0})

    def test_scan_with_item_filter_avoids_other_pair(self):
        self.docket.upload(self.ballots)
        report_rows = report(self.docket, Scan(18, items=("jade",)))["comparisons"]
        self.assertEqual([row["item"] for row in report_rows], ["jade"])
