from dataclasses import asdict, dataclass
from ..ballots.contracts import PairKey, code, contract, whole
from ..comparisons.contracts import Scan


@dataclass(frozen=True)
class Ticket:
    name: str
    item: str
    version: int
    reviewer: str
    at: int

    def __post_init__(self):
        code(self.name, "ticket")
        PairKey(self.item, self.version)
        code(self.reviewer, "reviewer")
        whole(self.at, "reservation time")

    @classmethod
    def read(cls, data):
        return cls(**contract(data, ("name", "item", "version", "reviewer", "at")))

    def record(self):
        return asdict(self)

    @property
    def key(self):
        return PairKey(self.item, self.version)


@dataclass(frozen=True)
class Access:
    ticket: str
    mode: str
    at: int

    def __post_init__(self):
        code(self.ticket, "review ticket")
        if self.mode not in ("blind", "full"):
            raise ValueError("desk mode must be blind or full")
        whole(self.at, "desk open time")

    @classmethod
    def read(cls, data):
        return cls(**contract(data, ("ticket", "mode", "at")))


@dataclass(frozen=True)
class Export:
    name: str
    scan: Scan
    minimum: int

    def __post_init__(self):
        code(self.name, "manifest name")
        whole(self.minimum, "release minimum", 1, 100000)

    @classmethod
    def read(cls, data):
        contract(data, ("name", "scan", "minimum"))
        return cls(data["name"], Scan.read(data["scan"]), data["minimum"])
