from blindrank.pedigree.service import Pedigree
from review_case import ReviewCase, document


class TestPedigree(ReviewCase):
    def test_wrapper_to_original_session(self):
        known = Pedigree.read(document("review-sources"))
        self.assertEqual(
            known.path("alpha-mirror", 12), ("alpha-mirror", "alpha", "r1")
        )
        self.assertEqual(known.path("beta", 12)[-1], "r2")

    def test_closed_upstream_excludes_child_even_if_active_locally(self):
        raw = document("review-sources")
        raw["sources"][0]["last"] = 14
        registry = Pedigree.read(raw)
        self.assertEqual(registry.path("alpha-mirror", 13)[-1], "r1")
        with self.assertRaises(LookupError):
            registry.path("alpha-mirror", 14)
        state = registry.source_status("alpha-mirror", 14)
        self.assertFalse(state["usable"])
        self.assertEqual([row["active"] for row in state["chain"]], [True, True, False])

    def test_gateway_cycle_cannot_install(self):
        raw = document("review-sources")
        raw["sources"][0]["upstream"] = "alpha-mirror"
        with self.assertRaisesRegex(ValueError, "circular"):
            Pedigree.read(raw)

    def test_unknown_gateway_cannot_install(self):
        raw = document("review-sources")
        raw["sources"][0]["upstream"] = "retired"
        with self.assertRaisesRegex(ValueError, "unknown upstream"):
            Pedigree.read(raw)

    def test_full_view_requires_curation_seat(self):
        registry = Pedigree.read(document("review-sources"))
        self.assertEqual(registry.available_seats("full", 20)[0]["reviewer"], "oncall")
        self.assertEqual(registry.available_seats("full", 28), [])
        self.assertEqual(
            registry.available_seats("blind", 28)[0]["reviewer"], "next-review"
        )

    def test_registry_links_wrappers_despite_snapshot_order(self):
        raw = document("review-sources")
        baseline = Pedigree.read(raw).linked(12)
        raw["sources"].reverse()
        self.assertEqual(Pedigree.read(raw).linked(12), baseline)
        self.assertEqual(baseline["r1"], ["alpha", "alpha-mirror", "r1"])
