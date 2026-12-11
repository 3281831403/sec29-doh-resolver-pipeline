"""Batch summary.

Ten fixed keys and nothing else: what was taken, what was refused and why, how
many names the table covers, how the answered questions were judged, how many
questions were asked, the miss counter and a version.
"""

from __future__ import annotations

import json
import time

FIELDS = (
    "accepted",
    "rejected",
    "reject_reasons",
    "names",
    "resolved",
    "nxdomain",
    "queries",
    "cache_misses",
    "version",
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
        "queries": int(stats.get("queries", 0)),
        "cache_misses": int(store["misses"]),
        "elapsed_ms": round(time.time() % 1000.0, 6),
        "version": "1",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1)