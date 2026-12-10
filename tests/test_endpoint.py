from email.message import Message
import json
from blindrank.endpoint.contracts import size_from
from blindrank.endpoint.service import Counter
from review_case import ReviewCase, document


class TestEndpoint(ReviewCase):
    def post(self, path, payload):
        return Counter(self.docket).handle("POST", path, json.dumps(payload).encode())

    def test_ready_route_includes_report_inventory(self):
        api = Counter(self.docket)
        self.assertEqual(api.handle("GET", "/healthz").data, {"available": True})
        self.assertIn(
            {"method": "POST", "path": "/holdout"},
            api.handle("GET", "/routes").data["routes"],
        )

    def test_upload_overlap_returns_conflict(self):
        self.assertEqual(self.post("/ballots", [self.row().record()]).status, 200)
        conflict = self.post("/ballots", [self.row(choice="tie").record()])
        self.assertEqual(conflict.status, 409)

    def test_desk_displays_ticket_binding_from_persisted_docket(self):
        self.post("/tickets", document("opal-ticket"))
        result = self.post("/desk", document("opal-blind"))
        self.assertEqual(result.data["version"], 1)
        self.assertEqual(result.data["ticket"], "check-opal")
        self.assertNotIn("provenance", result.data)

    def test_lineage_endpoint_does_not_count_reverse_wrapper_as_root(self):
        result = self.post("/docket/lineage", {"alias": "alpha-mirror", "at": 14})
        self.assertEqual(result.data["root"], "r1")
        self.assertEqual(len(result.data["chain"]), 3)

    def test_duplicate_content_length_is_rejected(self):
        envelope = Message()
        envelope["Content-Length"] = "2"
        envelope["Content-Length"] = "4"
        with self.assertRaisesRegex(ValueError, "length"):
            size_from(envelope)

    def test_candidate_explanation_scoped_to_valid_catalog_item(self):
        response = self.post(
            "/report/item", {"item": "undelivered", "scan": {"cutoff": 18}}
        )
        self.assertEqual(response.status, 404)
        self.assertIn("scope", response.data["error"])
