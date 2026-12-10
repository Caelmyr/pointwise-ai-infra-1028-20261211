from blindrank.ballots.contracts import Ballot
from blindrank.ballots.service import (
    SplitBallot,
    ballot_delays,
    delivery_buckets,
    raw_position_counts,
    receipt,
)
from review_case import ReviewCase


class TestBallots(ReviewCase):
    def test_left_and_right_can_identify_same_candidate(self):
        first, reverse = self.ballots[:2]
        self.assertEqual(first.choice, "left")
        self.assertEqual(reverse.choice, "right")
        self.assertEqual(first.selected(), reverse.selected())

    def test_unknown_choice_rejected_from_record(self):
        raw = self.ballots[0].record()
        raw["choice"] = "center"
        with self.assertRaisesRegex(ValueError, "judgment"):
            Ballot.read(raw)

    def test_raw_position_summary_keeps_skips_separate(self):
        receipt = [self.row(choice="skip"), self.row(1, choice="tie"), self.row(2)]
        self.assertEqual(
            raw_position_counts(receipt), {"left": 1, "right": 0, "tie": 1, "skip": 1}
        )

    def test_replays_use_earliest_receipt_regardless_of_replay_order(self):
        early = self.row(received=15)
        late = self.row(received=18)
        self.assertEqual(receipt(early, late), early)
        self.assertEqual(receipt(late, early), early)

    def test_mutated_choice_at_same_id_cannot_replay(self):
        with self.assertRaises(SplitBallot):
            receipt(self.row(), self.row(choice="tie"))

    def test_delay_distribution_uses_per_gateway_counts(self):
        items = [self.row(), self.row(2, received=17)]
        (alpha,) = ballot_delays(items)
        self.assertEqual(
            alpha, {"judge": "alpha", "min_delay": 2, "max_delay": 5, "ballots": 2}
        )

    def test_delivery_histogram_uses_half_open_bins(self):
        values = [self.row(received=15), self.row(received=16, identifier="second")]
        self.assertEqual([row["from"] for row in delivery_buckets(values, 4)], [12, 16])
