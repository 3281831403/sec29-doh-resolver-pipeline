"""Batch summary.

Twelve fixed keys and nothing else: what was taken, what was refused and why,
how many names the table covers, how the answered questions were judged, how
many questions were asked, the cache hit and miss counters.

The summary holds no clock reading and no other ambient value, so the same
state always renders to the same text.
"""

from __future__ import annotations

import json

FIELDS = (
    "accepted",
    "rejected",
    "reject_reasons",
    "names",
    "resolved",
    "nxdomain",
    "stale",
    "loop",
    "missing",
    "queries",
    "cache_hits",
    "cache_misses",
)


def summarise(state):
    """Collect the counters for a batch."""
    stats = state["stats"]
    index = state["index"]
    store = state["cache"].stats()
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": dict(stats.get("reject_reasons", {})),
        "names": len(index["names"]),
        "resolved": int(stats.get("resolved", 0)),
        "nxdomain": int(stats.get("nxdomain", 0)),
        "stale": int(stats.get("stale", 0)),
        "loop": int(stats.get("loop", 0)),
        "missing": int(stats.get("missing", 0)),
        "queries": int(stats.get("queries", 0)),
        "cache_hits": int(store["hits"]),
        "cache_misses": int(store["misses"]),
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
