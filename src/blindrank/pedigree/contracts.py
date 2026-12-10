from dataclasses import asdict, dataclass
from ..ballots.contracts import code, contract, whole


@dataclass(frozen=True)
class Source:
    alias: str
    upstream: str | None
    first: int
    last: int | None

    def __post_init__(self):
        code(self.alias, "gateway alias")
        if self.upstream is not None:
            code(self.upstream, "upstream gateway")
        whole(self.first, "first admissible tick")
        if self.last is not None:
            whole(self.last, "last admissible tick", self.first + 1)

    @classmethod
    def read(cls, raw):
        return cls(**contract(raw, ("alias", "upstream", "first", "last")))

    def record(self):
        return asdict(self)

    def open_at(self, tick):
        return self.first <= tick and (self.last is None or tick < self.last)


@dataclass(frozen=True)
class ReviewSeat:
    reviewer: str
    role: str
    opens: int
    stops: int

    def __post_init__(self):
        code(self.reviewer, "reviewer")
        if self.role not in ("blind", "curation"):
            raise ValueError("unknown seat role")
        whole(self.opens, "seat starts")
        whole(self.stops, "seat stops", self.opens + 1)

    @classmethod
    def read(cls, raw):
        return cls(**contract(raw, ("reviewer", "role", "opens", "stops")))

    def permits(self, view, tick):
        return self.opens <= tick < self.stops and (
            view == "blind" or self.role == "curation"
        )

    def record(self):
        return asdict(self)
