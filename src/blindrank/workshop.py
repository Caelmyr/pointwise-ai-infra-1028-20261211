import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from .agreement.service import report
from .ballots.contracts import Ballot, PairKey
from .comparisons.contracts import Scan
from .docket.service import Docket


def fixture(directory, name):
    return json.loads((Path(directory) / name).read_text(encoding="utf8"))


def stock(size, seed):
    rng = Random(seed)
    cases = []
    ballots = []
    for index in range(size):
        item = f"candidate-{index}"
        cases.append(
            {
                "item": item,
                "version": 1,
                "prompt": "sample",
                "began": 0,
                "candidates": ["a", "b"],
                "models": ["render-x", "rank-y"],
            }
        )
        for j, judge in enumerate(("alpha", "alpha-mirror", "beta")):
            order = ("b", "a") if j % 2 else ("a", "b")
            pick = rng.choice(["left", "right", "tie", "skip"])
            ballots.append(
                Ballot(
                    f"{index}-{j}",
                    judge,
                    PairKey(item, 1),
                    "sample",
                    *order,
                    pick,
                    index,
                    index + 1,
                )
            )
    return cases, ballots


def measure(directory, size):
    with TemporaryDirectory() as temp:
        db = Docket(Path(temp) / "bench.sqlite")
        cases, ballots = stock(size, 214)
        db.configure(cases, fixture(directory, "review-sources.json"))
        db.upload(ballots)
        frames = []
        tracemalloc.start()
        try:
            for _ in range(5):
                begin = perf_counter()
                outcome = report(db, Scan(size + 2))
                frames.append(perf_counter() - begin)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
    return {
        "items": len(outcome["comparisons"]),
        "ballots_per_second": len(ballots) * len(frames) / sum(frames),
        "p95_ms": max(frames) * 1000,
        "peak_bytes": peak,
    }


def fuzz(directory, rounds, seed):
    rng = Random(seed)
    aliases = fixture(directory, "review-sources.json")
    counted = 0
    with TemporaryDirectory() as temp:
        for turn in range(rounds):
            db = Docket(Path(temp) / f"replay-{turn}.sqlite")
            cases, ballots = stock(rng.randrange(2, 30), rng.randrange(2**32))
            db.configure(cases, aliases)
            db.upload(ballots)
            scan = Scan(50)
            outcome = report(db, scan)
            rng.shuffle(ballots)
            split = rng.randrange(1, len(ballots))
            db.upload(ballots[:split])
            db.upload(ballots[split:])
            if report(db, scan) != outcome:
                raise AssertionError(
                    f"ballot queue reorder changed report on trial {turn}, seed {seed}"
                )
            counted += len(ballots)
    return {"rounds": rounds, "seed": seed, "ballots_replayed": counted}
