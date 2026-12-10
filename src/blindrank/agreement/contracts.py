from dataclasses import dataclass
from fractions import Fraction
from ..ballots.contracts import code, whole


def quant(value):
    return (
        {"numerator": value.numerator, "denominator": value.denominator}
        if value is not None
        else None
    )


@dataclass(frozen=True)
class VoteCounts:
    first: int = 0
    second: int = 0
    tie: int = 0
    skipped: int = 0

    @property
    def participants(self):
        return self.first + self.second + self.tie + self.skipped

    def step(self, group):
        if group == "first":
            return VoteCounts(self.first + 1, self.second, self.tie, self.skipped)
        if group == "second":
            return VoteCounts(self.first, self.second + 1, self.tie, self.skipped)
        if group == "tie":
            return VoteCounts(self.first, self.second, self.tie + 1, self.skipped)
        if group == "skip":
            return VoteCounts(self.first, self.second, self.tie, self.skipped + 1)
        raise ValueError("unknown tally bucket")

    def combine(self, other):
        return VoteCounts(
            self.first + other.first,
            self.second + other.second,
            self.tie + other.tie,
            self.skipped + other.skipped,
        )

    def split(self):
        active = self.first + self.second
        return quant(Fraction(self.first, active)) if active else None

    def winner(self, pair):
        if self.first == self.second:
            return None
        return pair.candidates[self.first < self.second]

    def document(self, pair):
        return {
            "candidates": dict(zip(pair.candidates, (self.first, self.second))),
            "ties": self.tie,
            "skips": self.skipped,
            "first_share": self.split(),
            "decision": self.winner(pair),
            "active": self.first + self.second,
            "received": self.participants,
        }


@dataclass(frozen=True)
class Threshold:
    minimum: int
    label: str = "rolling"

    def __post_init__(self):
        whole(self.minimum, "minimum votes", 1, 100000)
        code(self.label, "threshold name")

    def passes(self, document):
        return document["active"] >= self.minimum and document["decision"] is not None
