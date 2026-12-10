from collections import defaultdict
from ..ballots.service import delivery_buckets
from ..comparisons.service import (
    by_source,
    group_coverage,
    orientation_groups,
    snapshot,
)
from .contracts import VoteCounts


def session_bucket(pair, marks):
    """Collapse every delivered ballot of one session into a single unit.

    A session resolves a candidate only when all of its effective decision
    ballots agree. Conflicting decision ballots make the session abstain from
    definite support. Sessions without any decision ballot stay tie/skip.
    """
    decisions = {mark.winner for mark in marks if mark.winner is not None}
    if len(decisions) > 1:
        return "conflicted", None
    if len(decisions) == 1:
        winner = decisions.pop()
        return ("first" if winner == pair.candidates[0] else "second"), winner
    choices = {mark.ballot.choice for mark in marks}
    if "tie" in choices:
        return "tie", None
    return "skip", None


def tally(pair, marks):
    by_session = defaultdict(list)
    for observation in marks:
        by_session[observation.session].append(observation)
    votes = VoteCounts()
    for session in sorted(by_session):
        bucket, _ = session_bucket(pair, by_session[session])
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


def session_support(selected, item):
    """Per-session view of the ballots behind one comparison.

    Lets a reviewer trace the voting basis: which original session each ballot
    came from, which candidate it decided, and how it was displayed.
    """
    pair = selected.pairs[item]
    marks = selected.admitted.get(item, ())
    by_session = defaultdict(list)
    for mark in marks:
        by_session[mark.session].append(mark)
    rows = []
    for session in sorted(by_session):
        members = by_session[session]
        bucket, winner = session_bucket(pair, members)
        rows.append(
            {
                "session": session,
                "bucket": bucket,
                "supports": winner,
                "gateways": sorted({mark.ballot.judge for mark in members}),
                "ballots": [mark.record() for mark in sorted(
                    members,
                    key=lambda row: (row.ballot.received, row.ballot.identifier),
                )],
            }
        )
    return rows


def counterproof(selected, item, candidate=None):
    """Find two ballots from different sessions that support one candidate.

    The pair must present opposite display orders, so the agreement cannot be
    explained by position bias. Returns None when no such witness exists.
    """
    pair = selected.pairs[item]
    marks = selected.admitted.get(item, ())
    wanted = candidate or tally(pair, marks).winner(pair)
    if wanted is None:
        return None
    supporting = [
        mark
        for mark in marks
        if mark.winner == wanted and mark.ballot.choice in ("left", "right")
    ]
    catalog = [mark for mark in supporting if mark.orientation == "catalog"]
    reversed_rows = [mark for mark in supporting if mark.orientation == "reversed"]
    for first in catalog:
        for second in reversed_rows:
            if first.session != second.session:
                return {
                    "candidate": wanted,
                    "catalog": first.record(),
                    "reversed": second.record(),
                }
    return None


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
    revealed = selected.reveals.get((pair.key.item, pair.key.version))
    return {
        "item": item,
        "version": pair.key.version,
        "prompt_digest": pair.prompt,
        "ballot_history": timeline(selected, item),
        "sessions": session_support(selected, item),
        "counterproofing": counterproof(selected, item),
        "orientation_tallies": by_orientation(pair, marks),
        "gateway_coverage": group_coverage(selected, item),
        "receipts_by_tick": delivery_buckets((mark.ballot for mark in marks), 4),
        "selected_comparison": tally(pair, marks).document(pair),
        "unblinded_at": revealed,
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
