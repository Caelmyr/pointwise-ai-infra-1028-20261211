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
        by_item = {row["item"]: row for row in result["comparisons"]}
        # jade's two ballots arrive through alpha and alpha-mirror, which share
        # upstream session r1, so the crossed display contributes one session.
        self.assertEqual(by_item["jade"]["votes"]["candidates"], {"a": 1, "b": 0})
        # opal's ballots arrive through alpha (r1) and beta (r2): two sessions.
        self.assertEqual(by_item["opal"]["votes"]["candidates"], {"a": 2, "b": 0})
        for row in result["comparisons"]:
            self.assertEqual(row["votes"]["decision"], "a")
        # raw position faces remain visible for debugging
        self.assertEqual(by_item["jade"]["orientation"]["catalog"]["left"], 1)
        self.assertEqual(by_item["jade"]["orientation"]["reversed"]["right"], 1)

    def test_tied_canonical_counts_have_no_default_winner(self):
        # two independent opal sessions that both abstain as a tie: no winner
        ties = [
            self.row(2, judge="alpha", choice="tie"),
            self.row(3, judge="beta", choice="tie"),
        ]
        self.docket.upload(ties)
        document = report(self.docket, Scan(18))["comparisons"][1]["votes"]
        self.assertIsNone(document["first_share"])
        self.assertIsNone(document["decision"])
        self.assertEqual(document["ties"], 2)
        self.assertEqual(document["active"], 0)

    def test_conflicting_decisions_in_one_session_supply_no_support(self):
        # jade-1 (alpha) picks a; a reversed jade-2 (alpha-mirror) picks b.
        # Both resolve to session r1, which conflicts and therefore abstains.
        self.docket.upload([self.row(), self.row(1, choice="left")])
        document = report(self.docket, Scan(18))["comparisons"][0]["votes"]
        self.assertEqual(document["candidates"], {"a": 0, "b": 0})
        self.assertEqual(document["conflicted"], 1)
        self.assertIsNone(document["decision"])

    def test_same_session_over_multiple_gateways_counts_once(self):
        self.docket.upload(self.ballots)
        details = explain(self.docket, Scan(18), "jade")
        self.assertEqual([row["session"] for row in details["sessions"]], ["r1"])
        self.assertEqual(details["sessions"][0]["gateways"], ["alpha", "alpha-mirror"])
        self.assertEqual(details["selected_comparison"]["winning_support"], 1)

    def test_counterproof_requires_distinct_sessions_and_opposite_orders(self):
        self.docket.upload(self.ballots)
        jade = explain(self.docket, Scan(18), "jade")["counterproofing"]
        opal = explain(self.docket, Scan(18), "opal")["counterproofing"]
        self.assertIsNone(jade)  # both jade ballots share session r1
        self.assertIsNotNone(opal)
        self.assertEqual(opal["catalog"]["session"], "r1")
        self.assertEqual(opal["reversed"]["session"], "r2")
        self.assertNotEqual(opal["catalog"]["session"], opal["reversed"]["session"])
        self.assertEqual(opal["catalog"]["orientation"], "catalog")
        self.assertEqual(opal["reversed"]["orientation"], "reversed")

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
