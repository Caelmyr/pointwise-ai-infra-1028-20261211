from dataclasses import asdict, dataclass
from ..ballots.contracts import Ballot, Pair, code, contract, whole


@dataclass(frozen=True)
class Scan:
    cutoff: int
    earliest: int = 0
    items: tuple = ()

    def __post_init__(self):
        whole(self.earliest, "first send tick")
        whole(self.cutoff, "last receipt tick", self.earliest + 1)
        for item in self.items:
            code(item, "comparison item")
        if self.items != tuple(sorted(set(self.items))):
            raise ValueError("items must be unique and sorted")

    @classmethod
    def read(cls, raw):
        contract(raw, ("cutoff",), ("earliest", "items"))
        bag = raw.get("items", [])
        if not isinstance(bag, list) or not all(
            isinstance(token, str) for token in bag
        ):
            raise ValueError("items filter must be an array of names")
        return cls(**{**raw, "items": tuple(sorted(bag))})

    def record(self):
        fields = asdict(self)
        fields["items"] = list(self.items)
        return fields

    def selects(self, case):
        return case.began < self.cutoff and (
            not self.items or case.key.item in self.items
        )


@dataclass(frozen=True)
class Mark:
    pair: Pair
    ballot: Ballot
    lineage: tuple

    def __post_init__(self):
        if self.ballot.pair != self.pair.key or self.ballot.prompt != self.pair.prompt:
            raise ValueError("mismatched pair or prompt")
        if set((self.ballot.left, self.ballot.right)) != set(self.pair.candidates):
            raise ValueError("ballot displayed a different comparison")
        if self.ballot.sent < self.pair.began:
            raise ValueError("ballot was sent before pair activation")
        if not self.lineage:
            raise ValueError("ballot requires a gateway lineage")

    @property
    def orientation(self):
        return "catalog" if self.ballot.left == self.pair.candidates[0] else "reversed"

    @property
    def session(self):
        """The original review session, i.e. the root upstream gateway.

        Several wrapper gateways can forward one reviewer's ballots; they all
        collapse onto the same root and therefore the same session.
        """
        return self.lineage[-1]

    @property
    def winner(self):
        return self.ballot.selected()

    def record(self):
        return {
            "identifier": self.ballot.identifier,
            "gateway": self.ballot.judge,
            "path": list(self.lineage),
            "session": self.session,
            "orientation": self.orientation,
            "left": self.ballot.left,
            "right": self.ballot.right,
            "choice": self.ballot.choice,
            "winner": self.winner,
            "sent": self.ballot.sent,
            "received": self.ballot.received,
        }
