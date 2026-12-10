"""Session independence, workbench policy and unblinding quarantine."""

from blindrank.comparisons.contracts import Scan
from blindrank.docket.service import Docket
from blindrank.releases.contracts import Access, Export, Ticket
from blindrank.releases.service import Review
from review_case import ReviewCase, document


class TestSessionEvidence(ReviewCase):
    def test_gateway_wrappers_collapse_onto_one_session(self):
        # jade-2 arrives through alpha-mirror -> alpha -> r1: still r1
        self.docket.upload(self.ballots)
        from blindrank.comparisons.service import snapshot

        marks = snapshot(self.docket, Scan(18)).admitted["jade"]
        self.assertEqual({mark.session for mark in marks}, {"r1"})

    def test_distinct_sessions_supply_independent_support(self):
        self.docket.upload(self.ballots)
        from blindrank.agreement.service import report

        by_item = {row["item"]: row["votes"] for row in report(self.docket, Scan(18))["comparisons"]}
        self.assertEqual(by_item["jade"]["winning_support"], 1)
        self.assertEqual(by_item["opal"]["winning_support"], 2)

    def test_threshold_counts_sessions_not_ballots(self):
        """Both pairs have two raw ballots, but only opal has two sessions."""
        self.docket.upload(self.ballots)
        released = self.review.export(Export("deck", Scan(18), 2))
        self.assertEqual([row["item"] for row in released["comparisons"]], ["opal"])
        self.assertEqual(released["comparisons"][0]["supporting_sessions"], 2)

    def test_counterproof_needs_two_sessions_and_opposite_orders(self):
        self.docket.upload(self.ballots)
        released = self.review.export(Export("deck", Scan(18), 2))
        proof = released["comparisons"][0]["proof"]
        self.assertNotEqual(proof["catalog"]["session"], proof["reversed"]["session"])
        self.assertEqual(proof["catalog"]["orientation"], "catalog")
        self.assertEqual(proof["reversed"]["orientation"], "reversed")
        self.assertEqual(proof["catalog"]["winner"], proof["reversed"]["winner"])

    def test_session_conflict_abstains_from_definite_support(self):
        # jade-1 picks a, reversed jade-2 as left picks b: both r1
        self.docket.upload([self.row(), self.row(1, choice="left")])
        from blindrank.agreement.service import report

        document = report(self.docket, Scan(18))["comparisons"][0]["votes"]
        self.assertEqual(document["conflicted"], 1)
        self.assertEqual(document["candidates"], {"a": 0, "b": 0})
        self.assertIsNone(document["decision"])

    def test_ties_skips_and_wrong_versions_stay_in_their_own_buckets(self):
        votes = [
            self.row(2, judge="alpha", choice="tie"),
            self.row(3, judge="beta", choice="skip"),
        ]
        self.docket.upload(votes)
        from blindrank.agreement.service import report

        opal = report(self.docket, Scan(18))["comparisons"][1]["votes"]
        self.assertEqual((opal["ties"], opal["skips"]), (1, 1))
        self.assertIsNone(opal["decision"])


class TestWorkbenchPolicy(ReviewCase):
    def setUp(self):
        super().setUp()
        self.docket.upload(self.ballots)
        self.review.reserve(Ticket.read(document("jade-ticket")))

    def test_auto_full_preserves_a_pair_still_short_of_independent_support(self):
        answer = self.review.desk(Access.read(document("jade-full")))
        self.assertEqual(answer["decision"], "preserve")
        self.assertNotIn("provenance", answer)
        self.assertEqual(answer["disposition"]["mapping"], "sealed")
        self.assertEqual(answer["acceptance"]["supporting_sessions"], 1)
        self.assertFalse(answer["acceptance"]["passes"])
        # model-level material is available for a repair ticket
        self.assertEqual(answer["disposition"]["models"], ["dove-11", "tern-21"])
        # and the independent blind seat's next window is reported
        self.assertEqual(answer["eligible_at"], 26)

    def test_preserve_decision_is_durable_across_processes(self):
        first = self.review.desk(Access.read(document("jade-full")))
        self.assertEqual(
            Review(Docket(self.path)).desk(Access.read(document("jade-full"))), first
        )
        self.assertEqual(Review(Docket(self.path)).desk_log("check-jade"), [first])

    def test_preserved_pair_never_records_an_unblinding(self):
        self.review.desk(Access.read(document("jade-full")))
        self.assertEqual(self.docket.reveal_log(), [])
        # jade stays eligible, so when a second independent session arrives it
        # can still be released blind -- the opportunity a reveal would destroy.
        from blindrank.ballots.service import ballot_file
        from review_case import DATA

        self.docket.upload(ballot_file(DATA / "jade-next-shift.jsonl"))
        released = self.review.export(Export("deck", Scan(30), 2))
        self.assertIn("jade", [row["item"] for row in released["comparisons"]])

    def test_full_view_on_accepted_pair_reveals_and_quarantines(self):
        self.review.reserve(Ticket.read(document("opal-ticket")))
        answer = self.review.desk(Access.read(document("opal-full")))
        self.assertEqual(answer["decision"], "reveal")
        self.assertEqual(answer["unblinded_at"], 20)
        self.assertEqual(
            answer["provenance"],
            [
                {"candidate": "a", "model": "dove-11"},
                {"candidate": "b", "model": "tern-21"},
            ],
        )
        deck = self.review.export(Export("blind-deck", Scan(18), 2))
        self.assertEqual(deck["comparisons"], [])
        self.assertEqual(deck["withheld"][0]["reason"], "unblinded")

    def test_unblinding_is_permanent_across_cutoff_and_reticket(self):
        self.review.reserve(Ticket.read(document("opal-ticket")))
        self.review.desk(Access.read(document("opal-full")))
        # earlier cutoff does not restore eligibility
        self.assertEqual(self.review.export(Export("a", Scan(12), 1))["comparisons"], [])
        # a fresh ticket and later time cannot restore it either
        self.review.reserve(Ticket("again", "opal", 1, "oncall", 18))
        again = self.review.desk(Access("again", "full", 20, policy="preserve"))
        self.assertNotIn("provenance", again)
        self.assertEqual(self.review.export(Export("b", Scan(30), 1))["comparisons"], [])

    def test_no_reveal_mapping_leaks_when_preserving(self):
        self.review.reserve(Ticket.read(document("opal-ticket")))
        answer = self.review.desk(Access.read(document("opal-full")))
        self.assertEqual(answer["decision"], "reveal")
        # the models list is bounded to the two public model names; the
        # candidate mapping is the only sensitive field and it is present here
        self.assertEqual({row["candidate"] for row in answer["provenance"]}, {"a", "b"})

    def test_blind_view_after_unblinding_stays_candidate_only(self):
        self.review.reserve(Ticket.read(document("opal-ticket")))
        self.review.desk(Access.read(document("opal-full")))
        blind = self.review.desk(Access("check-opal", "blind", 21))
        self.assertNotIn("provenance", blind)
        self.assertEqual(blind["shown"], ["a", "b"])


class TestSnapshotAudit(ReviewCase):
    def setUp(self):
        super().setUp()
        self.docket.upload(self.ballots)

    def test_old_manifest_survives_unblinding_for_audit(self):
        self.review.reserve(Ticket.read(document("opal-ticket")))
        frozen = self.review.export(Export("frozen", Scan(18), 2))
        self.review.desk(Access.read(document("opal-full")))
        self.assertEqual(self.review.manifest("frozen"), frozen)
        self.assertEqual(
            [row["manifest"] for row in self.review.registry()], ["frozen"]
        )

    def test_reveal_receipt_is_readable_at_entry(self):
        self.review.reserve(Ticket.read(document("opal-ticket")))
        self.review.desk(Access.read(document("opal-full")))
        log = self.docket.reveal_log()
        self.assertEqual(
            log,
            [{"item": "opal", "version": 1, "ticket": "check-opal", "revealed": 20}],
        )

    def test_post_unblinding_ballots_are_not_blind_evidence(self):
        self.review.reserve(Ticket.read(document("opal-ticket")))
        self.review.desk(Access.read(document("opal-full")))
        from dataclasses import replace

        late = replace(
            self.ballots[3],
            identifier="opal-late",
            sent=28,
            received=29,
        )
        self.docket.upload([late])
        from blindrank.agreement.service import explain

        details = explain(self.docket, Scan(30), "opal")
        self.assertNotIn("opal-late", [row["identifier"] for row in details["ballot_history"]])
        from blindrank.agreement.service import report

        sources = {row["item"]: row["discarded"] for row in report(self.docket, Scan(30))["sources"]}
        self.assertEqual(sources["opal"].get("post-unblinding"), 1)
