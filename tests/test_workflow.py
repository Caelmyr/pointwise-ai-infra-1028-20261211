import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from blindrank.__main__ import action, parser
from blindrank.docket.service import Docket
from blindrank.endpoint.service import Counter
from review_case import DATA, document


class TestWorkflow(TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.docket = self.root / "desk.sqlite"
        self.run_cli(
            "configure", DATA / "ranking-pairs.json", DATA / "review-sources.json"
        )

    def parse(self, *arguments):
        return parser().parse_args(["--docket", str(self.docket), *map(str, arguments)])

    def run_cli(self, *arguments):
        return action(self.parse(*arguments))

    def run_process(self, *arguments, expected=0):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "blindrank",
                "--docket",
                str(self.docket),
                *map(str, arguments),
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(result.returncode, expected, result.stderr)
        return json.loads(result.stdout if expected == 0 else result.stderr)

    def test_next_staffed_role_can_be_queried_before_and_after_shift(self):
        queued = self.run_cli("seats", "blind", 20)
        self.assertEqual(queued["next"], 26)
        self.assertEqual(
            [seat["reviewer"] for seat in queued["seats"]], ["next-review"]
        )
        now = self.run_cli("seats", "curation", 20)
        self.assertEqual(now["next"], 20)
        self.assertEqual([seat["reviewer"] for seat in now["seats"]], ["oncall"])
        closed = self.run_cli("seats", "curation", 25)
        self.assertEqual(closed, {"role": "curation", "next": None, "seats": []})

    def test_catalog_lists_versions_without_disclosing_model_names(self):
        catalog = self.run_cli("catalog", "jade")["catalog"]
        self.assertTrue(catalog)
        for entry in catalog:
            self.assertEqual(entry["item"], "jade")
            self.assertEqual(entry["candidate_count"], 2)
            self.assertNotIn("models", entry)
        self.assertEqual(
            [item["began"] for item in catalog],
            sorted(item["began"] for item in catalog),
        )

    def test_desk_reopen_persists_the_original_blind_receipt(self):
        self.run_cli("reserve", DATA / "opal-ticket.json")
        opened = self.run_cli("desk", DATA / "opal-blind.json")
        self.assertEqual(self.run_cli("history", "check-opal"), {"history": [opened]})
        followup_file = self.root / "reopen.json"
        followup_file.write_text(
            json.dumps({**document("opal-blind"), "at": 21}), encoding="utf8"
        )
        self.assertEqual(self.run_cli("desk", followup_file), opened)
        self.assertNotIn("provenance", opened)

    def test_open_missing_ticket_exits_without_a_receipt(self):
        failed = self.run_process("desk", DATA / "opal-blind.json", expected=2)
        self.assertIn("reserved", failed["error"])
        self.assertEqual(self.run_cli("status")["desk"], 0)

    def test_release_branches_read_independently_with_filter_and_cutoff(self):
        self.run_cli("collect", DATA / "gateway-ballots.jsonl")
        verified = self.root / "only-opal.json"
        verified.write_text(
            json.dumps(
                {
                    "name": "checked",
                    "scan": {"cutoff": 18, "items": ["opal"]},
                    "minimum": 2,
                }
            ),
            encoding="utf8",
        )
        released = self.run_cli("export", verified)
        self.assertEqual([row["item"] for row in released["comparisons"]], ["opal"])
        self.assertEqual(self.run_cli("manifest", "checked"), released)
        inventory = self.run_cli("manifests")["manifests"]
        self.assertEqual([row["manifest"] for row in inventory], ["checked"])
        self.assertEqual(inventory[0]["digest"], released["digest"])
        self.assertEqual(inventory[0]["cutoff"], 18)

    def test_late_upload_changes_future_view_but_preserves_old_scan(self):
        self.run_cli("collect", DATA / "gateway-ballots.jsonl")
        earlier = self.run_cli("explain", DATA / "early.json", "jade")
        self.run_cli("collect", DATA / "jade-next-shift.jsonl")
        self.assertEqual(self.run_cli("explain", DATA / "early.json", "jade"), earlier)
        later = self.run_cli("explain", DATA / "followup.json", "jade")
        self.assertGreater(len(later["ballot_history"]), len(earlier["ballot_history"]))

    def test_http_route_and_cli_report_matching_staffing_window(self):
        endpoint = Counter(Docket(self.docket))
        response = endpoint.handle("POST", "/docket/seats", b'{"role":"blind","at":20}')
        self.assertEqual(response.status, 200)
        self.assertEqual(response.data, self.run_cli("seats", "blind", 20))

    def test_full_request_preserves_blind_path_and_is_readable_at_entry(self):
        self.run_cli("collect", DATA / "gateway-ballots.jsonl")
        self.run_cli("reserve", DATA / "jade-ticket.json")
        answer = self.run_cli("desk", DATA / "jade-full.json")
        self.assertEqual(answer["decision"], "preserve")
        self.assertEqual(answer["eligible_at"], 26)
        self.assertNotIn("provenance", answer)
        # the durable receipt is what a fresh process reads back
        reader = subprocess.run(
            [
                sys.executable,
                "-m",
                "blindrank",
                "--docket",
                str(self.docket),
                "desk",
                str(DATA / "jade-full.json"),
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(json.loads(reader.stdout), answer)
        self.assertEqual(self.run_cli("reveals"), {"reveals": []})

    def test_accepted_full_request_unblinds_and_quarantines_the_pair(self):
        self.run_cli("collect", DATA / "gateway-ballots.jsonl")
        self.run_cli("reserve", DATA / "opal-ticket.json")
        answer = self.run_cli("desk", DATA / "opal-full.json")
        self.assertEqual(answer["decision"], "reveal")
        self.assertEqual(answer["unblinded_at"], 20)
        self.assertEqual(
            [row["candidate"] for row in answer["provenance"]], ["a", "b"]
        )
        self.assertEqual(
            self.run_cli("reveals")["reveals"][0]["ticket"], "check-opal"
        )
        deck = self.run_cli("export", DATA / "blind-deck.json")
        self.assertEqual(deck["comparisons"], [])
        self.assertEqual(deck["withheld"], [{"item": "opal", "version": 1, "reason": "unblinded", "unblinded_at": 20}])
