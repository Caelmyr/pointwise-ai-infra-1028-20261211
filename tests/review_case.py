from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from blindrank.ballots.service import ballot_file
from blindrank.docket.service import Docket
from blindrank.releases.service import Review

DATA = Path(__file__).resolve().parents[1] / "sample_data"


def document(stem):
    return json.loads((DATA / (stem + ".json")).read_text(encoding="utf8"))


def fixtures(stem="gateway-ballots"):
    return list(ballot_file(DATA / (stem + ".jsonl")))


class ReviewCase(TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "test.sqlite"
        self.docket = Docket(self.path)
        self.docket.configure(document("ranking-pairs"), document("review-sources"))
        self.review = Review(self.docket)
        self.ballots = fixtures()

    def row(self, index=0, **updates):
        return replace(self.ballots[index], **updates)
