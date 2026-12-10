from collections import Counter, defaultdict
from dataclasses import dataclass
from ..ballots.service import ballot_delays, raw_position_counts
from .contracts import Mark


@dataclass(frozen=True)
class Set:
    pairs: dict
    admitted: dict
    discarded: dict
    reveals: dict


def compare(window, sweep):
    selected = {}
    for key, case in window.catalog.items():
        if not sweep.selects(case):
            continue
        before = selected.get(key.item)
        if before is None or (before.began, before.key.version) < (
            case.began,
            case.key.version,
        ):
            selected[key.item] = case
    counters = defaultdict(Counter)
    admitted = defaultdict(list)
    for ballot in window.ballots:
        item = ballot.pair.item
        if item not in selected:
            continue
        pair = selected[item]
        if ballot.received >= sweep.cutoff or ballot.sent < sweep.earliest:
            counters[item]["window"] += 1
            continue
        if ballot.pair != pair.key:
            counters[item]["version"] += 1
            continue
        revealed = window.reveals.get((pair.key.item, pair.key.version))
        if revealed is not None and ballot.received >= revealed:
            counters[item]["post-unblinding"] += 1
            continue
        try:
            source = window.sources.path(ballot.judge, ballot.sent)
            mark = Mark(pair, ballot, source)
        except LookupError:
            counters[item]["excluded-gateway"] += 1
        except ValueError:
            counters[item]["incompatible-ballot"] += 1
        else:
            admitted[item].append(mark)
    return Set(
        selected,
        {item: tuple(marks) for item, marks in admitted.items()},
        dict(counters),
        dict(window.reveals),
    )


def snapshot(docket, sweep, conn=None):
    return compare(docket.window(sweep.cutoff, conn), sweep)


def by_source(selection):
    source_rows = []
    for item, pair in sorted(selection.pairs.items()):
        marks = selection.admitted.get(item, ())
        ballots = [row.ballot for row in marks]
        source_rows.append(
            {
                "item": item,
                "version": pair.key.version,
                "raw_positions": raw_position_counts(ballots),
                "return_time": ballot_delays(ballots),
                "discarded": dict(selection.discarded.get(item, {})),
            }
        )
    return source_rows


def orientation_groups(seen):
    counts = Counter((row.orientation, row.ballot.choice) for row in seen)
    return {
        kind: {
            choice: counts[kind, choice] for choice in ("left", "right", "tie", "skip")
        }
        for kind in ("catalog", "reversed")
    }


def group_coverage(selected, item):
    if item not in selected.pairs:
        raise LookupError("comparison item not present in selected window")
    counters = defaultdict(Counter)
    for row in selected.admitted.get(item, ()):
        bucket = counters[row.ballot.judge]
        bucket[row.orientation] += 1
        if row.winner is None:
            bucket["no-choice"] += 1
    return [
        {
            "gateway": alias,
            "catalog": seen["catalog"],
            "reversed": seen["reversed"],
            "no-choice": seen["no-choice"],
        }
        for alias, seen in sorted(counters.items())
    ]


def receipt_changes(earlier, later, item):
    new = {mark.ballot.identifier: mark for mark in later.admitted.get(item, ())}
    old = {mark.ballot.identifier: mark for mark in earlier.admitted.get(item, ())}
    return {
        "added": [new[key].record() for key in sorted(new.keys() - old.keys())],
        "dropped": [old[key].record() for key in sorted(old.keys() - new.keys())],
        "unchanged": len(new.keys() & old.keys()),
    }
