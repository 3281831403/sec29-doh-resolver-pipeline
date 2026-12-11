"""Target dashboard for the DoH answer pipeline.

Prints the current value of every acceptance target beside its limit.  Run it
from the repository root with the system Python:

    python tools/bench.py
"""

from __future__ import annotations

import gc
import json
import sys
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dohctl import index as index_mod, pipeline  # noqa: E402

BASE = 1700000000
TTL = 300
NOW = BASE + 100

MIXED_LIMIT = 540
HOT_LIMIT = 530
SINGLE_LIMIT = 6
SCALE_LIMIT = 918
PACK_SMALL_LIMIT = 3659
PACK_SCALE_LIMIT = 9434
PACK_PEAK_LIMIT = 49999
INTAKE_LIMIT = 1812

BAD_LINES = [
    "svc01.example.com\tA\t1\t1\t1700000000\t300\tsvc01.example.com:A:192.0.2.1",
    "svc01.example.com\tA\t0\t2\t1700000000\t300\tsvc01.example.com:A:192.0.2.1",
    "svc01.example.com\tMX\t0\t1\t1700000000\t300\tsvc01.example.com:A:192.0.2.1",
    "svc01.example.com\tA\t0\t1\t1700000000\t300\tsvc01.example.com:A:999.0.2.1",
    "svc01.example.com\tA\t0\t1\t1700000000\t90000\tsvc01.example.com:A:192.0.2.1",
    "-svc.example.com\tA\t0\t1\t1700000000\t300\tsvc.example.com:A:192.0.2.1",
    "svc01.example.com\tA\t0\t1\t170000000\t300\tsvc01.example.com:A:192.0.2.1",
    "svc01.example.com\tA\t0\t1\t1700000000\t300\tsvc01.example.com:A:192.0.2.1,",
    "svc01.example.com\tA\t0\t1\t1700000000\t300\tsvc01.example.com:A",
    "svc01.example.com\tA\t0\t1\t1700000000\t300\tsvc01.example.com:AAAA:zz",
    "svc01.example.com\tA\t0\t1\t1700000000\t300\tnope..example.com:A:192.0.2.1",
    "svc01.example.com\tA\t0\t1\t1700000000\t300",
    "",
    "svc01.example.com\tA\t0\t1\t1700000000\t-1\tsvc01.example.com:A:192.0.2.1",
    'svc01.example.com\tA\t0\t1\t1700000000\t300\t"bad":A:192.0.2.1',
]


def resp(qname, qtype, answers, status="0", ad=1, epoch=BASE, ttl=TTL):
    return "\t".join([qname, qtype, status, str(ad), str(epoch), str(ttl), answers])


def svc(number):
    return "svc%02d.example.com" % number


def corpus(count):
    lines = []
    for number in range(1, count + 1):
        name = svc(number)
        lines.append(resp(name, "A", "%s:A:192.0.2.%d" % (name, number % 250 + 1)))
    for number in range(1, count // 2 + 1):
        www = "www%02d.example.com" % number
        lines.append(resp(www, "A", "%s:CNAME:%s" % (www, svc(number))))
    for number in range(1, 5):
        lines.append(resp("nx%02d.example.com" % number, "A", "", status="3"))
    lines.append(resp("old.example.com", "A", "old.example.com:A:192.0.2.200", epoch=BASE - 1000, ttl=100))
    lines.append(resp("loop-a.example.com", "A", "loop-a.example.com:CNAME:loop-b.example.com"))
    lines.append(resp("loop-b.example.com", "A", "loop-b.example.com:CNAME:loop-a.example.com"))
    lines.append(resp("note.example.com", "TXT", "note.example.com:TXT:hello world"))
    lines.append(resp("plain.example.com", "A", "plain.example.com:A:192.0.2.201", ad=0))
    lines.append(resp("ghost.example.com", "A", "", status="3"))
    return lines


def base_asks(count):
    out = []
    for number in range(1, count + 1):
        out.append({"qname": svc(number), "qtype": "A"})
    for number in range(1, count // 2 + 1):
        out.append({"qname": "www%02d.example.com" % number, "qtype": "A"})
    out.append({"qname": "old.example.com", "qtype": "A"})
    out.append({"qname": "loop-a.example.com", "qtype": "A"})
    out.append({"qname": "note.example.com", "qtype": "TXT"})
    return out


def specs(count):
    out = []
    for offset in (0, 60):
        for item in base_asks(count):
            out.append({"qname": item["qname"], "qtype": item["qtype"], "now": NOW + offset})
    return out


def row(label, value, limit):
    mark = "ok  " if value <= limit else "FAIL"
    print("%-26s %10s   limit %-10s %s" % (label, value, limit, mark))


def main():
    print("doh answer targets")
    print("-" * 62)

    small = corpus(20)
    state = pipeline.open_batch(small)
    mixed = []
    for spec in specs(20)[:66]:
        mixed.extend((spec, dict(spec)))
    state["odometer"].reset()
    for spec in mixed:
        pipeline.resolve(state, spec)
    row("mixed ask units (132)", state["odometer"].clicks, MIXED_LIMIT)
    row("pack bytes (20 names)", len(index_mod.pack(state["index"])), PACK_SMALL_LIMIT)

    single = pipeline.open_batch(small)
    single["odometer"].reset()
    pipeline.resolve(single, {"qname": svc(1), "qtype": "A", "now": NOW})
    row("single ask units", single["odometer"].clicks, SINGLE_LIMIT)

    hot = pipeline.open_batch(small, capacity=8)
    hot["odometer"].reset()
    hot_specs = [{"qname": svc(number), "qtype": "A", "now": NOW} for number in range(1, 9)]
    for _ in range(30):
        for spec in hot_specs:
            pipeline.resolve(hot, spec)
    row("240 hot units", hot["odometer"].clicks, HOT_LIMIT)

    big = pipeline.open_batch(corpus(60))
    big["odometer"].reset()
    for spec in specs(60)[:160]:
        pipeline.resolve(big, spec)
    row("scale ask units (160)", big["odometer"].clicks, SCALE_LIMIT)
    data = index_mod.pack(big["index"])
    row("pack bytes (60 names)", len(data), PACK_SCALE_LIMIT)
    del data
    gc.collect()
    tracemalloc.start()
    index_mod.pack(big["index"])
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    row("pack peak bytes", peak, PACK_PEAK_LIMIT)

    batch = corpus(200)[:285] + BAD_LINES
    intake = pipeline.open_batch(batch)
    row("intake units (300)", intake["odometer"].clicks, INTAKE_LIMIT)
    report = pipeline.summary(intake)
    print("%-26s %10s   limit %-10s %s" % (
        "intake accepted", report.get("accepted", "?"), 285,
        "ok  " if report.get("accepted") == 285 else "FAIL"))
    print("%-26s %10s   limit %-10s %s" % (
        "intake rejected", report.get("rejected", "?"), 15,
        "ok  " if report.get("rejected") == 15 else "FAIL"))
    print("%-26s %10s   reasons %s" % (
        "refusal reasons", sum(report.get("reject_reasons", {}).values()),
        report.get("reject_reasons")))

    keys = len(pipeline.summary(state))
    print("%-26s %10s   limit %-10s %s" % ("summary keys", keys, 12, "ok  " if keys == 12 else "FAIL"))

    first = index_mod.pack(pipeline.open_batch(small)["index"])
    second = index_mod.pack(pipeline.open_batch(small)["index"])
    print("%-26s %10s   limit %-10s %s" % ("deterministic pack", int(first == second), 1,
                                           "ok  " if first == second else "FAIL"))
    print("%-26s %10s   limit %-10s %s" % (
        "deterministic text",
        int(pipeline.summary_text(state) == pipeline.summary_text(state)), 1,
        "ok  " if pipeline.summary_text(state) == pipeline.summary_text(state) else "FAIL"))

    cold = pipeline.open_batch(small, capacity=0)
    warm = pipeline.open_batch(small, capacity=3)
    same = all(
        pipeline.resolve(cold, spec) == pipeline.resolve(warm, spec)
        for spec in specs(20)
    )
    print("%-26s %10s   limit %-10s %s" % ("cold/warm agree", int(same), 1,
                                           "ok  " if same else "FAIL"))

    print("-" * 62)
    print("status line:", json.dumps(pipeline.summary(state), sort_keys=True)[:120] + "...")


if __name__ == "__main__":
    main()