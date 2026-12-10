import json

from ..agreement.contracts import Threshold
from ..agreement.service import counterproof, summarize, tally
from ..ballots.contracts import code
from ..comparisons.contracts import Scan
from ..comparisons.service import snapshot
from ..docket.contracts import AlreadyRecorded, check, encode, fingerprint
from .contracts import Ticket


def _blind_cutoff(at):
    return max(at, 1)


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

    def acceptance(self, pair, at, minimum, conn):
        """Independent-session acceptance for one pair at a reception cutoff."""
        selection = snapshot(self.docket, Scan(_blind_cutoff(at)), conn)
        votes = tally(pair, selection.admitted.get(pair.key.item, ()))
        document = votes.document(pair)
        revealed = selection.reveals.get((pair.key.item, pair.key.version))
        passing = Threshold(minimum).passes(document) and revealed is None
        return {
            "minimum": minimum,
            "supporting_sessions": document["winning_support"],
            "decision": document["decision"],
            "passes": passing,
            "unblinded_at": revealed,
        }

    def _record(self, conn, ticket, payload):
        digest = fingerprint(payload)
        row = conn.execute(
            "SELECT 1 FROM activity WHERE ticket=? AND digest=?", (ticket, digest)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO activity(ticket,digest,body) VALUES(?,?,?)",
                (ticket, digest, encode(payload)),
            )
        return payload

    def _preserve(self, conn, ticket, pair, message, acceptance):
        """Decline a full reveal so the pair keeps its blind acceptance path.

        The response carries model-level material (the model names in play, not
        their candidate mapping) so the on-call can file a repair ticket, while
        the candidate-to-model mapping stays sealed and the version stays
        eligible for the independent blind seat.
        """
        _, registry = self.docket.config(conn)
        seat = registry.next_seats("blind", message.at)
        payload = {
            "ticket": ticket.name,
            "item": ticket.item,
            "version": ticket.version,
            "prompt": pair.prompt,
            "shown": list(pair.candidates),
            "mode": message.mode,
            "opened": message.at,
            "decision": "preserve",
            "reason": "blind acceptance not yet met by independent sessions",
            "acceptance": acceptance,
            "disposition": {
                "route": "repair-ticket",
                "models": sorted(pair.models),
                "mapping": "sealed",
            },
            "eligible_at": seat["next"],
            "eligible_seats": seat["seats"],
        }
        return self._store(conn, ticket.name, "full", message.at, payload)

    def _store(self, conn, ticket, view, opened, payload):
        conn.execute(
            "INSERT INTO desk VALUES(?,?,?,?,?)",
            (ticket, view, opened, fingerprint(payload), encode(payload)),
        )
        return self._record(conn, ticket, payload)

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

            shown = {
                "ticket": ticket.name,
                "item": ticket.item,
                "version": ticket.version,
                "prompt": pair.prompt,
                "shown": list(pair.candidates),
                "mode": message.mode,
                "opened": message.at,
            }
            if message.mode == "blind":
                return self._store(conn, ticket.name, "blind", message.at, shown)

            # A full view permanently unblinds the candidate version. Honour it
            # only when doing so cannot cost the pair its blind acceptance.
            acceptance = self.acceptance(pair, message.at, message.minimum, conn)
            if message.policy == "preserve" or (
                message.policy == "auto" and not acceptance["passes"]
            ):
                return self._preserve(conn, ticket, pair, message, acceptance)

            revealed = self.docket.note_reveal(pair, ticket.name, message.at, conn)
            payload = {
                **shown,
                "decision": "reveal",
                "unblinded_at": revealed,
                "provenance": [
                    {"candidate": candidate, "model": model}
                    for candidate, model in zip(pair.candidates, pair.models)
                ],
            }
            return self._store(conn, ticket.name, "full", message.at, payload)

    def export(self, request):
        with self.docket.edit(True) as conn:
            current = snapshot(self.docket, request.scan, conn)
            threshold = Threshold(request.minimum)
            included = []
            withheld = []
            for row in summarize(current):
                key = (row["item"], row["version"])
                revealed = current.reveals.get(key)
                proof = counterproof(current, row["item"], row["votes"]["decision"])
                if request.blind and revealed is not None:
                    withheld.append(
                        {
                            "item": row["item"],
                            "version": row["version"],
                            "reason": "unblinded",
                            "unblinded_at": revealed,
                        }
                    )
                    continue
                if threshold.passes(row["votes"]) and proof is not None:
                    included.append(
                        {
                            "item": row["item"],
                            "version": row["version"],
                            "prompt": row["prompt"],
                            "winner": row["votes"]["decision"],
                            "supporting_sessions": row["votes"]["winning_support"],
                            "proof": proof,
                        }
                    )
            record = {
                "name": request.name,
                "scan": request.scan.record(),
                "minimum": request.minimum,
                "blind": request.blind,
                "comparisons": included,
                "withheld": withheld,
            }
            digest = self.docket.manifest(request.name, record, conn)
        return {"digest": digest, **record}

    def desk_log(self, ticket):
        name = code(ticket, "review ticket")
        with self.docket.edit() as conn:
            return [
                check((digest, body))
                for digest, body in conn.execute(
                    "SELECT digest,body FROM activity WHERE ticket=? ORDER BY seq",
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
