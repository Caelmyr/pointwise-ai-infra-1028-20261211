import json

from ..agreement.contracts import Threshold
from ..agreement.service import summarize
from ..ballots.contracts import code
from ..comparisons.service import snapshot
from ..docket.contracts import AlreadyRecorded, check, encode, fingerprint
from .contracts import Ticket


class Review:
    def __init__(self, docket):
        self.docket = docket

    def reserve(self, ticket):
        with self.docket.edit(True) as conn:
            catalog, clerk = self.docket.config(conn)
            if ticket.key not in catalog or catalog[ticket.key].began > ticket.at:
                raise LookupError("comparison version is unavailable")
            clerk.seat(ticket.reviewer, "blind", ticket.at)
            payload = ticket.record()
            earlier = conn.execute(
                "SELECT body FROM tickets WHERE name=?", (ticket.name,)
            ).fetchone()
            if earlier is not None and json.loads(earlier[0]) != payload:
                raise AlreadyRecorded(
                    "ticket already identifies a different reservation"
                )
            conn.execute(
                "INSERT OR IGNORE INTO tickets VALUES(?,?,?,?)",
                (ticket.name, ticket.item, ticket.version, encode(payload)),
            )
        return {
            "ticket": ticket.name,
            "reviewer": ticket.reviewer,
            "item": ticket.item,
            "version": ticket.version,
        }

    def desk(self, message):
        with self.docket.edit(True) as conn:
            row = conn.execute(
                "SELECT body FROM tickets WHERE name=?", (message.ticket,)
            ).fetchone()
            if row is None:
                raise LookupError("ticket has not been reserved")
            ticket = Ticket.read(json.loads(row[0]))
            catalog, clerk = self.docket.config(conn)
            if message.at < ticket.at:
                raise ValueError("review request predates reservation")
            clerk.seat(ticket.reviewer, message.mode, message.at)
            pair = catalog[ticket.key]
            previous = conn.execute(
                "SELECT digest,body FROM desk WHERE ticket=? AND view=?",
                (ticket.name, message.mode),
            ).fetchone()
            if previous is not None:
                return check(previous)
            payload = {
                "ticket": ticket.name,
                "item": ticket.item,
                "version": ticket.version,
                "prompt": pair.prompt,
                "shown": list(pair.candidates),
                "mode": message.mode,
                "opened": message.at,
            }
            if message.mode == "full":
                payload["provenance"] = [
                    {"candidate": candidate, "model": model}
                    for candidate, model in zip(pair.candidates, pair.models)
                ]
            conn.execute(
                "INSERT INTO desk VALUES(?,?,?,?,?)",
                (
                    ticket.name,
                    message.mode,
                    message.at,
                    fingerprint(payload),
                    encode(payload),
                ),
            )
        return payload

    def export(self, request):
        with self.docket.edit(True) as conn:
            current = snapshot(self.docket, request.scan, conn)
            threshold = Threshold(request.minimum)
            included = []
            for row in summarize(current):
                if threshold.passes(row["votes"]):
                    included.append(
                        {
                            "item": row["item"],
                            "version": row["version"],
                            "prompt": row["prompt"],
                            "winner": row["votes"]["decision"],
                        }
                    )
            record = {
                "name": request.name,
                "scan": request.scan.record(),
                "minimum": request.minimum,
                "comparisons": included,
            }
            digest = self.docket.manifest(request.name, record, conn)
        return {"digest": digest, **record}

    def desk_log(self, ticket):
        name = code(ticket, "review ticket")
        with self.docket.edit() as conn:
            return [
                check(row)
                for row in conn.execute(
                    "SELECT digest,body FROM desk WHERE ticket=? ORDER BY opened,view",
                    (name,),
                )
            ]

    def manifest(self, name):
        contents = self.docket.manifest(code(name, "manifest"))
        return {"digest": fingerprint(contents), **contents}

    def registry(self):
        with self.docket.edit() as conn:
            raw = conn.execute(
                "SELECT digest,body FROM manifests ORDER BY name"
            ).fetchall()
        result = []
        for checksum, text in raw:
            manifest = check((checksum, text))
            result.append(
                {
                    "manifest": manifest["name"],
                    "comparisons": len(manifest["comparisons"]),
                    "cutoff": manifest["scan"]["cutoff"],
                    "digest": checksum,
                }
            )
        return result

    def difference(self, left_name, right_name):
        left = self.manifest(left_name)
        right = self.manifest(right_name)
        low = {(row["item"], row["version"]): row for row in left["comparisons"]}
        high = {(row["item"], row["version"]): row for row in right["comparisons"]}
        return {
            "new": [high[key] for key in sorted(high.keys() - low.keys())],
            "removed": [low[key] for key in sorted(low.keys() - high.keys())],
            "winner_changes": [
                {
                    "item": key[0],
                    "version": key[1],
                    "earlier": low[key]["winner"],
                    "later": high[key]["winner"],
                }
                for key in sorted(low.keys() & high.keys())
                if low[key]["winner"] != high[key]["winner"]
            ],
        }
