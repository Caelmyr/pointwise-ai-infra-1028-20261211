from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
from .contracts import Ballot, Pair


class SplitBallot(ValueError):
    """A delivered ballot number did not retain its original contents."""


def receipt(first, second):
    if first.identifier != second.identifier:
        raise ValueError("ballot identity differs")
    if replace(first, received=second.received) != second:
        raise SplitBallot(f"ballot conflicts with prior delivery {first.identifier}")
    return first if first.received <= second.received else second


def ballot_file(name):
    resource = Path(name)
    with resource.open(encoding="utf8") as reader:
        for line_no, line in enumerate(reader, 1):
            if not line.strip():
                continue
            try:
                yield Ballot.read(json.loads(line))
            except ValueError as exc:
                raise ValueError(f"{resource.name}:{line_no} {exc}") from exc


def pair_catalog(raw):
    if not isinstance(raw, list):
        raise ValueError("comparison catalog must be an array")
    by_key = {}
    for item in raw:
        pair = Pair.read(item)
        if pair.key in by_key:
            raise ValueError(f"duplicate pair {pair.key.id()}")
        by_key[pair.key] = pair
    return by_key


def raw_position_counts(records):
    counts = Counter(row.choice for row in records)
    return {key: counts[key] for key in ("left", "right", "tie", "skip")}


def ballot_delays(records):
    sources = {}
    for item in records:
        delay = item.received - item.sent
        interval = sources.setdefault(item.judge, [delay, delay, 0])
        interval[0] = min(interval[0], delay)
        interval[1] = max(interval[1], delay)
        interval[2] += 1
    return [
        {"judge": judge, "min_delay": begin, "max_delay": end, "ballots": count}
        for judge, (begin, end, count) in sorted(sources.items())
    ]


def candidate_history(catalog, item):
    versions = [entry for key, entry in catalog.items() if key.item == item]
    versions.sort(key=lambda entry: (entry.began, entry.key.version))
    if not versions:
        raise LookupError(f"item {item} does not appear in comparison catalog")
    return [
        {
            "item": item,
            "version": entry.key.version,
            "began": entry.began,
            "prompt": entry.prompt,
            "candidate_count": len(entry.candidates),
        }
        for entry in versions
    ]


def delivery_buckets(records, step):
    from .contracts import whole

    whole(step, "bucket width", 1, 10**6)
    coverage = Counter()
    for ballot in records:
        bucket = ballot.received // step * step
        coverage[bucket, ballot.choice] += 1
    return [
        {"from": begin, "until": begin + step, "choice": choice, "count": size}
        for (begin, choice), size in sorted(coverage.items())
    ]
