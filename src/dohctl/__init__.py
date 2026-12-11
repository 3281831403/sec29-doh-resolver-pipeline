"""DNS over HTTPS answer review pipeline.

Stages exchange plain dicts; these shapes are the frozen contract:

    Answer  = {"owner": str, "rtype": str, "data": str}
    Record  = {"id": int, "qname": str, "qtype": str, "status": str,
               "ad": bool, "epoch": int, "ttl": int, "answers": [Answer]}
    Spec    = {"qname": str, "qtype": str, "now": int}
    Verdict = {"ok": bool, "status": str, "answers": [Answer],
               "ttl": int, "path": [str], "ad": bool}

One line is one resolver response: ``qname<TAB>qtype<TAB>status<TAB>ad<TAB>
epoch<TAB>ttl<TAB>answers``.  Status is ``0`` for an answer and ``3`` for a
name that does not exist.  Answers are comma separated ``owner:type:data``
items and may redirect through ``CNAME``.

A verdict is ``ok`` for a usable answer, ``nxdomain`` for a name that the
resolver says does not exist, ``stale`` when the newest response outlived its
ttl, ``loop`` when a redirect returns to a name already seen, and ``missing``
when no response covers the name.

Every stage charges abstract work units.  A caller may hand in an
:class:`Odometer`; without one the stage uses a throw-away counter, so
accounting never survives a call.
"""

from __future__ import annotations

__all__ = ["Odometer", "TYPES", "STATUSES", "VERDICTS", "__version__"]

__version__ = "1"

TYPES = ("A", "AAAA", "CNAME", "TXT")

STATUSES = ("0", "3")

VERDICTS = ("ok", "nxdomain", "stale", "loop", "missing", "bogus")

TTL_MAX = 86400
EPOCH_MIN = 1000000000
EPOCH_MAX = 1999999999
HOPS = 8


class Odometer:
    """Accumulates abstract work units."""

    __slots__ = ("clicks",)

    def __init__(self):
        self.clicks = 0

    def tick(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.clicks += amount

    def reset(self):
        self.clicks = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Odometer(clicks=%d)" % self.clicks