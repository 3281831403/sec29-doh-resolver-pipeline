"""Public smoke tests for the DoH answer pipeline.

Five checks: the batch summary shape, intake refusal, a direct answer, a
redirect that is followed, and a redirect that loops.
"""

from __future__ import annotations

from dohctl import pipeline

BASE = 1700000000
TTL = 300
NOW = BASE + 100

SUMMARY_KEYS = {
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
}


def line(qname, qtype, status, ad, epoch, ttl, answers):
    return "\t".join([qname, qtype, status, str(ad), str(epoch), str(ttl), answers])


def response(qname, qtype, answers, status="0", ad=1, epoch=BASE, ttl=TTL):
    return line(qname, qtype, status, ad, epoch, ttl, answers)


def sample():
    lines = [
        response("svc01.example.com", "A", "svc01.example.com:A:192.0.2.1"),
        response("www01.example.com", "A", "www01.example.com:CNAME:svc01.example.com"),
        response("note.example.com", "TXT", 'note.example.com:TXT:hello world'),
        response("nx01.example.com", "A", "", status="3"),
    ]
    return lines


def test_batch_summary_shape():
    state = pipeline.open_batch(sample())
    report = pipeline.summary(state)
    assert set(report) == SUMMARY_KEYS
    assert report["accepted"] == 4
    assert report["rejected"] == 0
    assert report["names"] == 4
    assert report["queries"] == 0


def test_intake_refuses_broken_response():
    lines = sample() + [
        line("svc01.example.com", "A", "1", 1, BASE, TTL, "svc01.example.com:A:192.0.2.1"),
        line("svc01.example.com", "A", "0", 2, BASE, TTL, "svc01.example.com:A:192.0.2.1"),
        line("svc01.example.com", "MX", "0", 1, BASE, TTL, "svc01.example.com:A:192.0.2.1"),
        line("svc01.example.com", "A", "0", 1, BASE, TTL, "svc01.example.com:A:999.0.2.1"),
    ]
    state = pipeline.open_batch(lines)
    assert state["stats"]["accepted"] == 4
    assert state["stats"]["rejected"] == 4
    assert state["stats"]["reject_reasons"] == {"status": 1, "ad": 1, "qtype": 1, "answers": 1}


def test_direct_answer():
    state = pipeline.open_batch(sample())
    verdict = pipeline.resolve(state, {"qname": "svc01.example.com", "qtype": "A", "now": NOW})
    assert verdict["ok"] is True
    assert verdict["status"] == "ok"
    assert verdict["path"] == ["svc01.example.com"]
    assert verdict["ttl"] == TTL
    assert verdict["ad"] is True
    assert verdict["answers"] == [
        {"owner": "svc01.example.com", "rtype": "A", "data": "192.0.2.1"}
    ]


def test_redirect_is_followed():
    state = pipeline.open_batch(sample())
    verdict = pipeline.resolve(state, {"qname": "www01.example.com", "qtype": "A", "now": NOW})
    assert verdict["status"] == "ok"
    assert verdict["path"] == ["www01.example.com", "svc01.example.com"]
    assert verdict["answers"] == [
        {"owner": "svc01.example.com", "rtype": "A", "data": "192.0.2.1"}
    ]


def test_loop_and_nxdomain():
    lines = sample() + [
        response("loop-a.example.com", "A", "loop-a.example.com:CNAME:loop-b.example.com"),
        response("loop-b.example.com", "A", "loop-b.example.com:CNAME:loop-a.example.com"),
    ]
    state = pipeline.open_batch(lines)
    loop = pipeline.resolve(state, {"qname": "loop-a.example.com", "qtype": "A", "now": NOW})
    assert loop["ok"] is False
    assert loop["status"] == "loop"
    denied = pipeline.resolve(state, {"qname": "nx01.example.com", "qtype": "A", "now": NOW})
    assert denied["status"] == "nxdomain"
    assert denied["ok"] is True