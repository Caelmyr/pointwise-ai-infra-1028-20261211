from collections import defaultdict
from ..ballots.service import delivery_buckets
from ..comparisons.service import (
    by_source,
    group_coverage,
    orientation_groups,
    snapshot,
)
from .contracts import VoteCounts


def tally(pair, marks):
    votes = VoteCounts()
    for observation in marks:
        if observation.winner is None:
            bucket = observation.ballot.choice
        elif observation.winner == pair.candidates[0]:
            bucket = "first"
        else:
            bucket = "second"
        votes = votes.step(bucket)
    return votes


def summarize(selection):
    result = []
    for item, pair in sorted(selection.pairs.items()):
        marks = selection.admitted.get(item, ())
        totals = tally(pair, marks)
        result.append(
            {
                "item": item,
                "version": pair.key.version,
                "prompt": pair.prompt,
                "orientation": orientation_groups(marks),
                "votes": totals.document(pair),
            }
        )
    return result


def report(docket, sweep):
    selected = snapshot(docket, sweep)
    return {
        "scan": sweep.record(),
        "comparisons": summarize(selected),
        "sources": by_source(selected),
        "margin_index": rank_margin(selected),
    }


def timeline(selected, item):
    records = selected.admitted.get(item, ())
    return [
        mark.record()
        for mark in sorted(
            records, key=lambda row: (row.ballot.received, row.ballot.identifier)
        )
    ]


def by_orientation(pair, marks):
    groups = defaultdict(list)
    for mark in marks:
        groups[mark.orientation].append(mark)
    return {
        view: tally(pair, values).document(pair)
        for view, values in sorted(groups.items())
    }


def explain(docket, sweep, item):
    selected = snapshot(docket, sweep)
    pair = selected.pairs.get(item)
    if pair is None:
        raise LookupError("comparison item absent from report scope")
    marks = selected.admitted.get(item, ())
    return {
        "item": item,
        "version": pair.key.version,
        "prompt_digest": pair.prompt,
        "ballot_history": timeline(selected, item),
        "orientation_tallies": by_orientation(pair, marks),
        "gateway_coverage": group_coverage(selected, item),
        "receipts_by_tick": delivery_buckets((mark.ballot for mark in marks), 4),
        "selected_comparison": tally(pair, marks).document(pair),
    }


def rank_margin(selected):
    records = []
    for item, pair in sorted(selected.pairs.items()):
        votes = tally(pair, selected.admitted.get(item, ()))
        records.append(
            {
                "item": item,
                "version": pair.key.version,
                "selected": votes.winner(pair),
                "vote_gap": abs(votes.first - votes.second),
                "ballots": votes.participants,
            }
        )
    return sorted(records, key=lambda row: (-row["vote_gap"], row["item"]))
