from dataclasses import asdict, dataclass
import re

_IDENT = re.compile(r"[a-z0-9][a-z0-9.-]{0,47}\Z")


def code(value, usage):
    if not isinstance(value, str) or not _IDENT.fullmatch(value):
        raise ValueError(f"invalid {usage}")
    return value


def whole(value, usage, low=0, high=2**53 - 1):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{usage} is outside [{low}, {high}]")
    return value


def contract(mapping, needs, also=()):
    if not isinstance(mapping, dict):
        raise ValueError("expected JSON object")
    keys = mapping.keys()
    if not set(needs) <= keys or keys - set(needs) - set(also):
        raise ValueError(f'invalid fields for {", ".join(needs)}')
    return mapping


@dataclass(frozen=True, order=True)
class PairKey:
    item: str
    version: int

    def __post_init__(self):
        code(self.item, "review item")
        whole(self.version, "candidate version", 1)

    def id(self):
        return f"{self.item}/{self.version}"


@dataclass(frozen=True)
class Pair:
    key: PairKey
    prompt: str
    candidates: tuple[str, str]
    models: tuple[str, str]
    began: int

    def __post_init__(self):
        code(self.prompt, "prompt digest")
        whole(self.began, "pair activation")
        if len(self.candidates) != 2 or len(set(self.candidates)) != 2:
            raise ValueError("review pair requires two distinct candidates")
        if len(self.models) != 2:
            raise ValueError("review pair requires two model names")
        for value in self.candidates:
            code(value, "candidate key")
        for value in self.models:
            code(value, "model name")

    @classmethod
    def read(cls, data):
        contract(data, ("item", "version", "prompt", "candidates", "models", "began"))
        if not isinstance(data["candidates"], list) or not isinstance(
            data["models"], list
        ):
            raise ValueError("candidates and models require arrays")
        return cls(
            PairKey(data["item"], data["version"]),
            data["prompt"],
            tuple(data["candidates"]),
            tuple(data["models"]),
            data["began"],
        )

    def record(self):
        raw = asdict(self)
        raw.update(raw.pop("key"))
        raw["candidates"] = list(self.candidates)
        raw["models"] = list(self.models)
        return raw


@dataclass(frozen=True)
class Ballot:
    identifier: str
    judge: str
    pair: PairKey
    prompt: str
    left: str
    right: str
    choice: str
    sent: int
    received: int

    def __post_init__(self):
        code(self.identifier, "ballot ID")
        code(self.judge, "judge gateway")
        code(self.prompt, "prompt digest")
        for side in (self.left, self.right):
            code(side, "displayed candidate")
        if self.left == self.right or self.choice not in (
            "left",
            "right",
            "tie",
            "skip",
        ):
            raise ValueError("invalid judgment")
        whole(self.sent, "ballot creation")
        whole(self.received, "receipt time", self.sent)

    @classmethod
    def read(cls, data):
        contract(
            data,
            (
                "identifier",
                "judge",
                "item",
                "version",
                "prompt",
                "left",
                "right",
                "choice",
                "sent",
                "received",
            ),
        )
        pair = PairKey(data["item"], data["version"])
        return cls(
            pair=pair,
            **{
                key: value
                for key, value in data.items()
                if key not in ("item", "version")
            },
        )

    def record(self):
        raw = asdict(self)
        raw.update(raw.pop("pair"))
        return raw

    def selected(self):
        return {"left": self.left, "right": self.right}.get(self.choice)
