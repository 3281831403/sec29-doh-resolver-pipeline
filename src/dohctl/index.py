"""Latest response table.

A response is filed under the pair (query name, query type).  When several
responses cover one pair the one captured most recently (largest epoch) is
kept.  Ties are broken by the response content so that shuffling the input
lines cannot change the table.

The packed form lists one row per pair, most compactly, and is byte-for-byte
stable for a given table.
"""

from __future__ import annotations

import json

from . import Odometer

PACK_TAG = "doh-answers/1"


def _signature(record):
    """An order independent sort key for selecting the newest response."""
    return (
        int(record["epoch"]),
        str(record["status"]),
        1 if record["ad"] else 0,
        int(record["ttl"]),
        tuple(
            (str(answer["owner"]), str(answer["rtype"]), str(answer["data"]))
            for answer in record["answers"]
        ),
    )


def build(records, odometer=None):
    """Fold responses into the latest table."""
    odometer = odometer if odometer is not None else Odometer()
    latest = {}
    for record in records:
        odometer.tick(1)
        key = (record["qname"], record["qtype"])
        signature = _signature(record)
        held = latest.get(key)
        if held is None or signature > held[0]:
            latest[key] = (signature, record)
    table = {}
    for key in sorted(latest):
        record = latest[key][1]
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
                [[answer["owner"], answer["rtype"], answer["data"]]
                 for answer in entry["answers"]],
            ]
        )
    payload = {"k": PACK_TAG, "r": rows}
    return json.dumps(
        payload, indent=None, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")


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
