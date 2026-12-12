"""Question screening and answer resolution.

A question names an owner, a type and the moment to answer at.  Screening
checks that exactly those three fields are present, that the owner is a well
formed lower case name, that the type is known and that the moment is a plain
integer inside the supported epoch window.  A question that fails is answered
``bogus`` and touches no counter.

Resolution reads the newest response filed for the queried pair.  A ``3``
status is a denial (``nxdomain``); no filed response at all is ``missing``.  An
answer that lives past its own ttl is ``stale``.  A ``CNAME`` at the queried
name is followed to its target, recording every hop in ``path`` in order; the
verdict keeps the smallest ttl of the whole path and the ``ad`` flag is the and
of every response on it.  Returning to a name already on the path is ``loop``.

A response that is still inside its freshness window contributes the answers of
the queried type owned by the final name.

Accounting is one unit per accepted question plus one unit for each redirect
hop, so an answer reused from the cache is the cheapest path of all.
"""

from __future__ import annotations

from . import EPOCH_MAX, EPOCH_MIN, HOPS, Odometer, TYPES
from .ingest import name_ok

NOW_MAX = 2147483647

FIELDS = ("qname", "qtype", "now")


def screen(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "shape"
    if set(spec) != set(FIELDS):
        return False, "fields"
    qname = spec["qname"]
    if not isinstance(qname, str) or not name_ok(qname):
        return False, "qname"
    qtype = spec["qtype"]
    if not isinstance(qtype, str) or qtype not in TYPES:
        return False, "qtype"
    now = spec["now"]
    if isinstance(now, bool) or not isinstance(now, int):
        return False, "now"
    if not EPOCH_MIN <= now <= NOW_MAX:
        return False, "now"
    return True, ""


def _bogus(reason):
    return {"ok": False, "status": "bogus", "answers": [], "ttl": 0, "path": [],
            "ad": False}


def _result(status, answers, ttl, path, ad, ok=False):
    return {
        "ok": ok,
        "status": status,
        "answers": answers,
        "ttl": ttl,
        "path": path,
        "ad": ad,
    }


def _stale(entry, now):
    """True when ``entry`` is outside its own freshness window."""
    return now > int(entry["epoch"]) + int(entry["ttl"])


def _terminal_answers(entry, name, qtype):
    return [
        dict(answer)
        for answer in entry["answers"]
        if answer["rtype"] == qtype and answer["owner"] == name
    ]


def _redirect(entry, name, qtype):
    """The redirect target at ``name``, or ``None``."""
    if qtype == "CNAME":
        return None
    for answer in entry["answers"]:
        if answer["rtype"] == "CNAME" and answer["owner"] == name:
            return answer["data"]
    return None


def resolve(index, cache, spec, odometer=None):
    """Answer one question; returns a verdict dict."""
    odometer = odometer if odometer is not None else Odometer()
    good, reason = screen(spec)
    if not good:
        return _bogus(reason)

    qname = spec["qname"]
    qtype = spec["qtype"]
    now = spec["now"]
    key = (qname, qtype, now)

    cached = cache.take(key)
    if cached is not None:
        odometer.tick(1)
        return cached

    odometer.tick(1)

    table = index["table"]
    path = [qname]
    seen = {qname}
    current = qname
    ttl = None
    ad = True

    while True:
        entry = table.get((current, qtype))
        if entry is None:
            return _result("missing", [], 0, path, False)
        if _stale(entry, now):
            return _result("stale", [], 0, path, False)

        entry_ttl = int(entry["ttl"])
        ttl = entry_ttl if ttl is None else min(ttl, entry_ttl)
        ad = ad and bool(entry["ad"])

        if entry["status"] == "3":
            return _result("nxdomain", [], ttl, path, ad, ok=True)

        target = _redirect(entry, current, qtype)
        if target is not None:
            if target in seen or len(path) >= HOPS:
                return _result("loop", [], 0, path, False)
            odometer.tick(1)
            path.append(target)
            seen.add(target)
            current = target
            continue

        answers = _terminal_answers(entry, current, qtype)
        verdict = _result("ok", answers, ttl, path, ad, ok=True)
        cache.hold(key, verdict)
        return verdict
