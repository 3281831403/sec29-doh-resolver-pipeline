"""End to end wiring for one resolver export.

``open_batch`` turns raw lines into the state later calls work against;
``resolve`` answers one question; ``summary`` and ``summary_text`` expose the
batch summary.
"""

from __future__ import annotations

from . import Odometer
from .cache import Cache, DEFAULT_CAPACITY
from . import index as index_mod
from . import ingest as ingest_mod
from . import query as query_mod
from . import report as report_mod


def open_batch(lines, capacity=DEFAULT_CAPACITY, odometer=None):
    """Build the state for a batch of raw lines."""
    odometer = odometer if odometer is not None else Odometer()
    lines = list(lines)
    records, reasons = ingest_mod.parse(lines, odometer)
    table = index_mod.build(records, odometer)
    accepted = len(records)
    stats = {
        "seen": len(lines),
        "accepted": accepted,
        "rejected": len(lines) - accepted,
        "reject_reasons": reasons,
        "resolved": 0,
        "nxdomain": 0,
        "stale": 0,
        "loop": 0,
        "missing": 0,
        "queries": 0,
    }
    return {
        "capacity": int(capacity),
        "records": records,
        "index": table,
        "cache": Cache(capacity),
        "odometer": odometer,
        "stats": stats,
    }


def resolve(state, spec, odometer=None):
    """Answer one question; a verdict dict."""
    odometer = state["odometer"]
    verdict = query_mod.resolve(state["index"], state["cache"], spec, odometer)
    stats = state["stats"]
    if verdict["status"] == "bogus":
        return verdict
    stats["queries"] += 1
    status = verdict["status"]
    if status == "ok":
        stats["resolved"] += 1
    elif status in ("nxdomain", "stale", "loop", "missing"):
        stats[status] += 1
    return verdict


def summary(state):
    """Return the batch summary for a state."""
    return report_mod.summarise(state)


def summary_text(state):
    """Return the rendered batch summary for a state."""
    return report_mod.render(report_mod.summarise(state))
