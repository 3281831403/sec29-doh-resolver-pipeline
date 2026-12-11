"""Latest response table.

A response is filed under the pair (query name, query type).  When several
responses cover one pair the first one filed is kept.

The packed form lists one row per pair with the answers as they arrived.
"""

from __future__ import annotations

import json
import time

from . import Odometer

PACK_TAG = "doh-answers/1"


def build(records, odometer=None):
    """Fold responses into the latest table."""
    odometer = odometer if odometer is not None else Odometer()
    latest = {}
    for record in records:
        odometer.tick(1)
        key = (record["qname"], record["qtype"])
        held = latest.get(key)
        if held is None:
            latest[key] = record
    table = {}
    for key in sorted(latest):
        record = latest[key]
        odometer.tick(1 + len(record["answers"]))
        table[key] = {
            "status": record["status"],
            "ad": record["ad"],
            "epoch": record["epoch"],
            "ttl": record["ttl"],
            "answers": [dict(answer) for answer in record["answers"]],
        }
    return {"table": table, "order": sorted(table),
            "names": sorted({name for name, _rtype in table})}


def pack(index):
    """Write the table out as bytes."""
    rows = []
    for qname, qtype in index["order"]:
        entry = index["table"][(qname, qtype)]
        rows.append(
            [
                qname,
                qtype,
                entry["status"],
                1 if entry["ad"] else 0,
                entry["epoch"],
                entry["ttl"],
                [[answer["owner"], answer["rtype"], answer["data"]] for answer in entry["answers"]],
            ]
        )
    payload = {"k": PACK_TAG, "r": rows, "t": round(time.time(), 6)}
    return json.dumps(payload, indent=1).encode("utf-8")


def unpack(data):
    """Rebuild a table from :func:`pack` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("k") != PACK_TAG:
        raise ValueError("unknown resolver payload")
    table = {}
    for qname, qtype, status, ad, epoch, ttl, answers in payload["r"]:
        table[(qname, qtype)] = {
            "status": status,
            "ad": bool(ad),
            "epoch": int(epoch),
            "ttl": int(ttl),
            "answers": [
                {"owner": owner, "rtype": rtype, "data": data}
                for owner, rtype, data in answers
            ],
        }
    order = sorted(table)
    names = sorted({name for name, _rtype in table})
    return {"table": table, "order": order, "names": names}