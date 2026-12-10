from blindrank.ballots.service import SplitBallot
from blindrank.docket.contracts import AlreadyRecorded
from blindrank.docket.service import Docket
from review_case import ReviewCase, document


class TestDocket(ReviewCase):
    def test_arbitrary_upload_groups_and_retries_keep_unique_count(self):
        self.docket.upload(self.ballots[:1])
        self.docket.upload(self.ballots[1:])
        replayed = self.docket.upload(self.ballots[::-1])
        self.assertEqual(replayed, {"recorded": 0, "replayed": 4})
        self.assertEqual(Docket(self.path).status()["ballots"], 4)

    def test_conflict_rolls_back_peer_ballots(self):
        self.docket.upload([self.row()])
        with self.assertRaises(SplitBallot):
            self.docket.upload([self.row(1), self.row(choice="tie")])
        self.assertEqual(self.docket.status()["ballots"], 1)

    def test_docket_exposes_exclusive_cutoff(self):
        self.docket.upload(self.ballots)
        self.assertEqual(len(self.docket.window(14).ballots), 0)
        self.assertEqual(len(self.docket.window(15).ballots), 2)

    def test_registry_cannot_change_after_binding(self):
        raw = document("ranking-pairs")
        raw[0]["prompt"] = "new"
        with self.assertRaisesRegex(AlreadyRecorded, "pairs"):
            self.docket.configure(raw, document("review-sources"))
        self.assertEqual(self.docket.catalog_item("jade")[0]["prompt"], "summarize-v1")

    def test_manifest_checksum_protects_content(self):
        self.docket.manifest("example", {"kept": 3})
        with self.docket.edit(True) as conn:
            conn.execute(
                "UPDATE manifests SET body=? WHERE name=?", ('{"kept":7}', "example")
            )
        with self.assertRaisesRegex(ValueError, "digest"):
            self.docket.manifest("example")

    def test_extent_reports_first_and_last_receipt(self):
        self.docket.upload(self.ballots)
        (one,) = self.docket.upload_extent("jade")
        self.assertEqual(
            one,
            {
                "item": "jade",
                "version": 1,
                "ballots": 2,
                "first_received": 14,
                "last_received": 15,
            },
        )
