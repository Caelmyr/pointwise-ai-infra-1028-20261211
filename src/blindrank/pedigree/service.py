from collections import defaultdict
from .contracts import ReviewSeat, Source
from ..ballots.contracts import code, contract, whole


class Pedigree:
    def __init__(self, nodes, desks):
        self.bindings = {}
        self.seats = {}
        for gateway in nodes:
            if gateway.alias in self.bindings:
                raise ValueError(f"duplicate source {gateway.alias}")
            self.bindings[gateway.alias] = gateway
        for seat in desks:
            if seat.reviewer in self.seats:
                raise ValueError(f"duplicate seat {seat.reviewer}")
            self.seats[seat.reviewer] = seat
        self._paths = {}
        for alias in sorted(self.bindings):
            self._paths[alias] = self._follow(alias)

    def _follow(self, alias):
        path = []
        seen = set()
        while alias is not None:
            if alias in seen:
                raise ValueError(f"circular gateway inheritance at {alias}")
            if alias not in self.bindings:
                raise ValueError(f"unknown upstream gateway {alias}")
            seen.add(alias)
            path.append(self.bindings[alias])
            alias = path[-1].upstream
        return tuple(path)

    @classmethod
    def read(cls, raw):
        contract(raw, ("sources", "seats"))
        if not isinstance(raw["sources"], list) or not isinstance(raw["seats"], list):
            raise ValueError("sources and seats must be arrays")
        return cls(map(Source.read, raw["sources"]), map(ReviewSeat.read, raw["seats"]))

    def record(self):
        return {
            "sources": [value.record() for _, value in sorted(self.bindings.items())],
            "seats": [value.record() for _, value in sorted(self.seats.items())],
        }

    def path(self, name, tick):
        code(name, "gateway alias")
        whole(tick, "source tick")
        if name not in self._paths or not all(
            node.open_at(tick) for node in self._paths[name]
        ):
            raise LookupError(f"gateway {name} does not have an active lineage")
        return tuple(node.alias for node in self._paths[name])

    def seat(self, name, view, at):
        if name not in self.seats or not self.seats[name].permits(view, at):
            raise LookupError("review seat cannot open the requested view")
        return self.seats[name]

    def linked(self, tick):
        roots = defaultdict(list)
        for alias in sorted(self._paths):
            try:
                path = self.path(alias, tick)
            except LookupError:
                continue
            roots[path[-1]].append(alias)
        return dict(sorted(roots.items()))

    def source_status(self, name, tick):
        code(name, "gateway alias")
        whole(tick, "source tick")
        if name not in self._paths:
            raise LookupError(f"unknown source {name}")
        result = []
        for record in self._paths[name]:
            result.append(
                {
                    "alias": record.alias,
                    "upstream": record.upstream,
                    "opened": record.first,
                    "closed": record.last,
                    "active": record.open_at(tick),
                }
            )
        return {
            "alias": name,
            "root": self._paths[name][-1].alias,
            "usable": all(row["active"] for row in result),
            "chain": result,
        }

    def available_seats(self, view, at):
        whole(at, "seat query time")
        if view not in ("blind", "full"):
            raise ValueError("unknown requested desk mode")
        return [
            seat.record()
            for _, seat in sorted(self.seats.items())
            if seat.permits(view, at)
        ]

    def next_seats(self, role, after):
        whole(after, "seat query time")
        if role not in ("blind", "curation"):
            raise ValueError("unknown review role")
        candidates = [
            seat
            for seat in self.seats.values()
            if seat.role == role and seat.stops > after
        ]
        if not candidates:
            return {"role": role, "next": None, "seats": []}
        eligible_at = min(max(after, seat.opens) for seat in candidates)
        ready = [
            seat.record()
            for seat in sorted(candidates, key=lambda seat: seat.reviewer)
            if seat.opens <= eligible_at < seat.stops
        ]
        return {"role": role, "next": eligible_at, "seats": ready}
