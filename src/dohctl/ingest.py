"""Intake for one export of resolver responses.

A line is seven tab separated facts: ``qname<TAB>qtype<TAB>status<TAB>ad<TAB>
epoch<TAB>ttl<TAB>answers``.  The name is one to four lower case labels with no
trailing dot, the type is one of four known kinds, the status is ``0`` or
``3``, ``ad`` is ``0`` or ``1``, the epoch is ten digits, the ttl is at most a
day, and every answer is ``owner:type:data`` with data fitting its type.

An entry is taken whole or refused under the first rule it broke.  Reading a
line costs one unit; taking it costs two more.
"""

from __future__ import annotations

import ipaddress
import re

from . import EPOCH_MAX, EPOCH_MIN, Odometer, STATUSES, TTL_MAX, TYPES

NAME_MAX = 64
LABEL_MAX = 63

_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,%d}[a-z0-9])?$" % (LABEL_MAX - 2))
_ADDRESS = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")


def name_ok(text):
    """True when ``text`` is a well formed name."""
    if not isinstance(text, str) or not text or len(text) > NAME_MAX:
        return False
    labels = text.split(".")
    if not 1 <= len(labels) <= 4:
        return False
    return all(_LABEL.match(label) for label in labels)


def data_ok(rtype, data):
    """True when ``data`` fits ``rtype``."""
    if not isinstance(data, str):
        return False
    if rtype == "CNAME":
        return name_ok(data)
    if rtype == "A":
        match = _ADDRESS.match(data)
        return bool(match) and all(int(octet) <= 255 for octet in match.groups())
    if rtype == "AAAA":
        if not data or "%" in data or len(data) > 39:
            return False
        try:
            ipaddress.IPv6Address(data)
        except ValueError:
            return False
        return True
    if rtype == "TXT":
        return 0 < len(data) <= 120 and '"' not in data and ":" not in data
    return False


def answers_ok(text):
    """True when the answer list is empty or well formed."""
    if text == "":
        return True
    for item in text.split(","):
        parts = item.split(":", 2)
        if len(parts) != 3:
            return False
        owner, rtype, data = parts
        if not name_ok(owner) or rtype not in TYPES or not data_ok(rtype, data):
            return False
    return True


def parse_answers(text):
    """Split an answer list into plain dicts."""
    answers = []
    if text == "":
        return answers
    for item in text.split(","):
        owner, rtype, data = item.split(":", 2)
        answers.append({"owner": owner, "rtype": rtype, "data": data})
    return answers


def parse(lines, odometer=None):
    """Split raw lines into records; returns ``(records, reasons)``."""
    odometer = odometer if odometer is not None else Odometer()
    records = []
    reasons = {}

    def refuse(code):
        reasons[code] = reasons.get(code, 0) + 1

    for line in lines:
        odometer.tick(1)
        if not isinstance(line, str):
            refuse("shape")
            continue
        parts = line.split("\t")
        if len(parts) != 7:
            refuse("shape")
            continue
        qname, qtype, status, ad, epoch_text, ttl_text, answers_text = parts
        if not name_ok(qname):
            refuse("qname")
            continue
        if qtype not in TYPES:
            refuse("qtype")
            continue
        if status not in STATUSES:
            refuse("status")
            continue
        if ad not in ("0", "1"):
            refuse("ad")
            continue
        if (len(epoch_text) != 10 or not epoch_text.isdigit()
                or not EPOCH_MIN <= int(epoch_text) <= EPOCH_MAX):
            refuse("epoch")
            continue
        if not ttl_text.isdigit() or int(ttl_text) > TTL_MAX:
            refuse("ttl")
            continue
        if not answers_ok(answers_text):
            refuse("answers")
            continue
        odometer.tick(2)
        records.append(
            {
                "id": len(records),
                "qname": qname,
                "qtype": qtype,
                "status": status,
                "ad": ad == "1",
                "epoch": int(epoch_text),
                "ttl": int(ttl_text),
                "answers": parse_answers(answers_text),
            }
        )
    return records, reasons
