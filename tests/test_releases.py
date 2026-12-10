from blindrank.comparisons.contracts import Scan
from blindrank.docket.contracts import AlreadyRecorded
from blindrank.docket.service import Docket
from blindrank.releases.contracts import Access, Export, Ticket
from blindrank.releases.service import Review
from review_case import ReviewCase, document


class TestReleases(ReviewCase):
    def setUp(self):
        super().setUp()
        self.docket.upload(self.ballots)
        self.review.reserve(Ticket.read(document("opal-ticket")))

    def test_blind_view_omits_model_provenance(self):
        content = self.review.desk(Access.read(document("opal-blind")))
        self.assertEqual(content["shown"], ["a", "b"])
        self.assertNotIn("provenance", content)

    def test_wrong_reviewer_cannot_request_full_view(self):
        self.review.reserve(Ticket("other", "jade", 1, "next-review", 27))
        with self.assertRaisesRegex(LookupError, "cannot open"):
            self.review.desk(Access("other", "full", 28))

    def test_reserved_ticket_cannot_be_rebound(self):
        with self.assertRaises(AlreadyRecorded):
            self.review.reserve(Ticket("check-opal", "jade", 1, "oncall", 18))

    def test_replaying_blind_workbench_open_keeps_receipt(self):
        initial = self.review.desk(Access("check-opal", "blind", 20))
        reader = Review(Docket(self.path))
        self.assertEqual(reader.desk(Access("check-opal", "blind", 21)), initial)
        self.assertEqual(reader.desk_log("check-opal"), [initial])

    def test_manifest_survives_reopen_with_same_fingerprint(self):
        issued = self.review.export(Export("single", Scan(18, items=("opal",)), 2))
        self.assertEqual(Review(Docket(self.path)).manifest("single"), issued)
        self.assertEqual(issued["comparisons"][0]["item"], "opal")

    def test_latest_manifest_difference_lists_new_item_key(self):
        self.review.export(Export("single", Scan(18, items=("opal",)), 2))
        self.review.export(Export("empty", Scan(12), 2))
        report = self.review.difference("empty", "single")
        self.assertEqual([record["item"] for record in report["new"]], ["opal"])
        self.assertEqual(report["removed"], [])
