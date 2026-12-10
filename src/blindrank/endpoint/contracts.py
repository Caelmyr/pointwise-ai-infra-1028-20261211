from dataclasses import dataclass
import json

ROUTES = {
    ("GET", "/healthz"): "health",
    ("GET", "/routes"): "routes",
    ("GET", "/docket"): "status",
    ("POST", "/setup"): "setup",
    ("POST", "/ballots"): "ballots",
    ("POST", "/report"): "report",
    ("POST", "/tickets"): "tickets",
    ("POST", "/desk"): "desk",
    ("POST", "/holdout"): "holdout",
    ("POST", "/report/item"): "explain",
    ("POST", "/docket/item"): "catalog",
    ("POST", "/docket/lineage"): "lineage",
    ("POST", "/docket/seats"): "seats",
    ("GET", "/docket/reveals"): "reveals",
    ("POST", "/ballots/extent"): "extent",
    ("GET", "/holdout"): "manifest_registry",
    ("POST", "/holdout/compare"): "difference",
    ("POST", "/desk/history"): "history",
    ("POST", "/holdout/read"): "manifest",
}


@dataclass(frozen=True)
class Result:
    status: int
    data: dict

    def json(self):
        return json.dumps(self.data, sort_keys=True, allow_nan=False).encode("utf8")


def size_from(headers):
    if headers.get("Transfer-Encoding"):
        raise ValueError("expected fixed size JSON request")
    got = headers.get_all("Content-Length", ())
    if not got:
        return 0
    if (
        len(got) != 1
        or len(got[0]) > 7
        or not got[0].isascii()
        or not got[0].isdecimal()
    ):
        raise ValueError("malformed request length")
    size = int(got[0])
    if size > 2**20:
        raise ValueError("request exceeds maximum upload length")
    return size


def object_content(method, body):
    if method == "GET":
        if body:
            raise ValueError("GET request must be empty")
        return None
    if not body or len(body) > 2**20:
        raise ValueError("missing or oversized JSON content")
    return json.loads(body)
