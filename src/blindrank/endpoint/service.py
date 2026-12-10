from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from ..agreement.service import explain, report
from ..ballots.contracts import Ballot, code, contract, whole
from ..ballots.service import SplitBallot
from ..comparisons.contracts import Scan
from ..docket.contracts import AlreadyRecorded
from ..releases.contracts import Access, Export, Ticket
from ..releases.service import Review
from .contracts import ROUTES, Result, object_content, size_from


class Counter:
    def __init__(self, docket):
        self.docket = docket
        self.review = Review(docket)
        self.mapping = {
            "health": lambda _: {"available": True},
            "routes": lambda _: {
                "routes": [{"method": verb, "path": path} for verb, path in ROUTES]
            },
            "status": lambda _: docket.status(),
            "setup": self.setup,
            "ballots": self.ballots,
            "report": lambda raw: report(docket, Scan.read(raw)),
            "tickets": lambda raw: self.review.reserve(Ticket.read(raw)),
            "desk": lambda raw: self.review.desk(Access.read(raw)),
            "holdout": lambda raw: self.review.export(Export.read(raw)),
            "history": self.history,
            "manifest": self.manifest,
            "explain": self.explain,
            "catalog": self.catalog,
            "lineage": self.lineage,
            "seats": self.seats,
            "extent": self.extent,
            "manifest_registry": lambda _: {"manifests": self.review.registry()},
            "reveals": lambda _: {"reveals": self.docket.reveal_log()},
            "difference": self.difference,
        }

    def setup(self, raw):
        contract(raw, ("pairs", "pedigree"))
        return self.docket.configure(raw["pairs"], raw["pedigree"])

    def ballots(self, raw):
        if not isinstance(raw, list):
            raise ValueError("ballot uploads require a list")
        return self.docket.upload(map(Ballot.read, raw))

    def explain(self, raw):
        contract(raw, ("scan", "item"))
        return explain(self.docket, Scan.read(raw["scan"]), code(raw["item"], "item"))

    def catalog(self, raw):
        contract(raw, ("item",))
        return {"catalog": self.docket.catalog_item(code(raw["item"], "item"))}

    def lineage(self, raw):
        contract(raw, ("alias", "at"))
        return self.docket.describe_sources(
            code(raw["alias"], "gateway"), whole(raw["at"], "source tick")
        )

    def extent(self, raw):
        contract(raw, (), ("item",))
        item = code(raw["item"], "item") if "item" in raw else None
        return {"windows": self.docket.upload_extent(item)}

    def seats(self, raw):
        contract(raw, ("role", "at"))
        return self.docket.find_seats(raw["role"], raw["at"])

    def difference(self, raw):
        contract(raw, ("earlier", "later"))
        return self.review.difference(raw["earlier"], raw["later"])

    def history(self, raw):
        contract(raw, ("ticket",))
        return {"history": self.review.desk_log(raw["ticket"])}

    def manifest(self, raw):
        contract(raw, ("name",))
        return self.review.manifest(raw["name"])

    def handle(self, verb, target, body=b""):
        try:
            path = urlsplit(target)
            if path.netloc or path.scheme or path.fragment or path.query:
                raise ValueError("expected a simple resource address")
            action = ROUTES.get((verb, path.path))
            if action is None:
                return Result(404, {"error": "unknown review resource"})
            return Result(200, self.mapping[action](object_content(verb, body)))
        except (AlreadyRecorded, SplitBallot) as exc:
            return Result(409, {"error": str(exc)})
        except LookupError as exc:
            return Result(404, {"error": str(exc)})
        except ValueError as exc:
            return Result(400, {"error": str(exc)})


def serve(docket, address):
    counter = Counter(docket)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self._request()

        def do_POST(self):
            self._request()

        def _request(self):
            try:
                size = size_from(self.headers)
                body = self.rfile.read(size)
                if len(body) != size:
                    raise ValueError("HTTP delivery ended before its declared length")
            except ValueError as exc:
                answer = Result(400, {"error": str(exc)})
            else:
                answer = counter.handle(self.command, self.path, body)
            content = answer.json()
            self.send_response(answer.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    with ThreadingHTTPServer(address, Handler) as app:
        app.serve_forever()
