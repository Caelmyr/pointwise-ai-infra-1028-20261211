import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from .agreement.service import explain, report
from .ballots.service import ballot_file
from .comparisons.contracts import Scan
from .docket.service import Docket
from .endpoint.service import serve
from .releases.contracts import Access, Export, Ticket
from .releases.service import Review
from .workshop import fixture, fuzz, measure


def file_json(name):
    return json.loads(Path(name).read_text(encoding="utf8"))


def parser():
    arguments = argparse.ArgumentParser(prog="blindrank")
    arguments.add_argument("--docket", default="review.sqlite")
    arguments.add_argument("--samples", default="sample_data")
    actions = arguments.add_subparsers(dest="action", required=True)
    setup = actions.add_parser("configure")
    setup.add_argument("pairs")
    setup.add_argument("sources")
    for action in ("collect", "report", "reserve", "desk", "export"):
        actions.add_parser(action).add_argument("file")
    actions.add_parser("manifest").add_argument("name")
    actions.add_parser("history").add_argument("ticket")
    item = actions.add_parser("explain")
    item.add_argument("scan")
    item.add_argument("item")
    actions.add_parser("catalog").add_argument("item")
    lineage = actions.add_parser("lineage")
    lineage.add_argument("source")
    lineage.add_argument("at", type=int)
    seats = actions.add_parser("seats")
    seats.add_argument("role", choices=("blind", "curation"))
    seats.add_argument("at", type=int)
    actions.add_parser("manifests")
    diff = actions.add_parser("compare")
    diff.add_argument("earlier")
    diff.add_argument("later")
    actions.add_parser("reveals")
    actions.add_parser("status")
    actions.add_parser("demo")
    actions.add_parser("bench").add_argument("--size", type=int, default=300)
    perturb = actions.add_parser("fuzz")
    perturb.add_argument("--rounds", type=int, default=9)
    perturb.add_argument("--seed", type=int, default=429)
    http = actions.add_parser("serve")
    http.add_argument("--bind", default="127.0.0.1")
    http.add_argument("--port", type=int, default=8073)
    return arguments


def demo(directory):
    def load(name):
        return fixture(directory, name)

    with TemporaryDirectory() as temp:
        docket = Docket(Path(temp) / "demo.sqlite")
        docket.configure(load("ranking-pairs.json"), load("review-sources.json"))
        docket.upload(ballot_file(Path(directory) / "gateway-ballots.jsonl"))
        review = Review(docket)
        reserved = review.reserve(Ticket.read(load("opal-ticket.json")))
        seen = review.desk(Access.read(load("opal-blind.json")))
        released = review.export(Export.read(load("blind-deck.json")))
        return {
            "report": report(docket, Scan(18)),
            "ticket": reserved,
            "desk": seen,
            "holdout": released,
        }


def action(args):
    if args.action == "demo":
        return demo(args.samples)
    if args.action == "bench":
        if not 1 <= args.size <= 100000:
            raise ValueError("size must be within [1,100000]")
        return measure(args.samples, args.size)
    if args.action == "fuzz":
        if not 1 <= args.rounds <= 1000:
            raise ValueError("rounds must be within [1,1000]")
        return fuzz(args.samples, args.rounds, args.seed)
    docket = Docket(args.docket)
    review = Review(docket)
    if args.action == "configure":
        return docket.configure(file_json(args.pairs), file_json(args.sources))
    if args.action == "collect":
        return docket.upload(ballot_file(args.file))
    if args.action == "report":
        return report(docket, Scan.read(file_json(args.file)))
    if args.action == "reserve":
        return review.reserve(Ticket.read(file_json(args.file)))
    if args.action == "desk":
        return review.desk(Access.read(file_json(args.file)))
    if args.action == "export":
        return review.export(Export.read(file_json(args.file)))
    if args.action == "explain":
        return explain(docket, Scan.read(file_json(args.scan)), args.item)
    if args.action == "catalog":
        return {"catalog": docket.catalog_item(args.item)}
    if args.action == "lineage":
        return docket.describe_sources(args.source, args.at)
    if args.action == "seats":
        return docket.find_seats(args.role, args.at)
    if args.action == "manifests":
        return {"manifests": review.registry()}
    if args.action == "reveals":
        return {"reveals": docket.reveal_log()}
    if args.action == "compare":
        return review.difference(args.earlier, args.later)
    if args.action == "manifest":
        return review.manifest(args.name)
    if args.action == "history":
        return {"history": review.desk_log(args.ticket)}
    if args.action == "status":
        return docket.status()
    serve(docket, (args.bind, args.port))


def main():
    flags = parser()
    try:
        result = action(flags.parse_args())
    except (ValueError, LookupError, OSError) as exc:
        flags.exit(2, json.dumps({"error": str(exc)}) + "\n")
    if result is not None:
        print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
