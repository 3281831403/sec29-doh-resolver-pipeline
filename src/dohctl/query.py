"""Question screening and answer resolution.

A question names an owner, a type and the moment to answer at.  Screening checks
that the three names are present, that the owner is a string and that the type
is known.

Resolution reads the response filed for the queried pair and returns its
answers of the queried type.  A name the resolver denies answers ``nxdomain``.

Every accepted question costs one unit per filed response.
"""

from __future__ import annotations

from . import HOPS, Odometer, TTL_MAX, TYPES

NOW_MAX = 2147483647


def screen(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "shape"
    if not {"qname", "qtype", "now"} <= set(spec):
        return False, "fields"
    if not isinstance(spec["qname"], str):
        return False, "qname"
    if spec["qtype"] not in TYPES:
        return False, "qtype"
    if not isinstance(spec["now"], int):
        return False, "now"
    return True, ""


def _bogus(reason):
    return {"ok": False, "status": "bogus", "answers": [], "ttl": 0, "path": [], "ad": False}


def _result(status, answers, ttl, path, ad, ok=False):
    return {
        "ok": ok,
        "status": status,
        "answers": answers,
        "ttl": ttl,
        "path": path,
        "ad": ad,
    }


def resolve(index, cache, spec, odometer=None):
    """Answer one question; returns a verdict dict."""
    odometer = odometer if odometer is not None else Odometer()
    good, reason = screen(spec)
    if not good:
        return _bogus(reason)

    odometer.tick(1)
    qname = spec["qname"]
    qtype = spec["qtype"]
    now = spec["now"]
    key = (qname, qtype, now)
    cached = cache.take(key)
    if cached is not None:
        return cached

    for _name, _rtype in index["order"]:
        odometer.tick(1)

    entry = index["table"].get((qname, qtype))
    if entry is None:
        return _result("missing", [], 0, [], False)
    if entry["status"] == "3":
        verdict = _result("nxdomain", [], entry["ttl"], [qname], entry["ad"], ok=True)
        cache.hold(key, verdict)
        return verdict
    answers = [
        dict(answer)
        for answer in entry["answers"]
        if answer["rtype"] == qtype and answer["owner"] == qname
    ]
    verdict = _result("ok", answers, entry["ttl"], [qname], entry["ad"], ok=True)
    cache.hold(key, verdict)
    return verdict