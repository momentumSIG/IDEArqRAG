"""Unit tests for src.pilot_worker (Upstash queue worker).

No network, no model load: fake Redis, fake answer, fake clock.

    python tests/test_pilot_worker.py
"""
from __future__ import annotations

import json
import logging
import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from src import pilot_worker as pw


class FakeRedis:
    def __init__(self, jobs=()):
        self.queue = list(jobs)  # RPOP takes from the end; tests use pop(0) order
        self.store = {}
        self.cmds = []

    def push(self, job):
        self.queue.append(job if isinstance(job, str) else json.dumps(job))

    def execute(self, *cmd):
        self.cmds.append(cmd)
        op = cmd[0].upper()
        if op == "RPOP":
            return self.queue.pop(0) if self.queue else None
        if op == "SET":
            self.store[cmd[1]] = (cmd[2], cmd[3:])
            return "OK"
        raise AssertionError(f"unexpected command {cmd}")

    def sets(self, key):
        return [c for c in self.cmds if c[0].upper() == "SET" and c[1] == key]


class FakeResult:
    route = "vector"
    latency_ms = 42

    def __init__(self, q):
        self.q = q

    def to_dict(self):
        return {"answer": "hola", "sources": [], "route": self.route,
                "latency_ms": self.latency_ms}


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


class ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def make(redis, answer=FakeResult, clock=None):
    clock = clock or Clock()
    log = logging.getLogger("test_pilot_worker")
    log.setLevel(logging.DEBUG)
    log.handlers.clear()
    h = ListHandler()
    log.addHandler(h)
    log.propagate = False
    w = pw.PilotWorker(redis, answer, clock=clock.now, sleep=clock.sleep, logger=log)
    return w, clock, h


def test_done_result_written():
    r = FakeRedis()
    w, clock, _ = make(r)
    r.push({"id": "abc", "question": "q?", "created_at": clock.now() - 5})
    w.step()
    val, opts = r.store["pilot:result:abc"]
    d = json.loads(val)
    assert d["status"] == "done" and d["answer"] == "hola" and d["route"] == "vector"
    assert list(opts) == ["EX", 3600], opts


def test_error_written_on_exception():
    def boom(q):
        raise ValueError("kaput")

    r = FakeRedis()
    w, clock, _ = make(r, answer=boom)
    r.push({"id": "e1", "question": "q", "created_at": clock.now()})
    w.step()
    val, opts = r.store["pilot:result:e1"]
    d = json.loads(val)
    assert d == {"status": "error", "error": "ValueError: kaput"}, d
    assert list(opts) == ["EX", 3600]


def test_expired_job_rejected_without_answering():
    called = []
    r = FakeRedis()
    w, clock, _ = make(r, answer=lambda q: called.append(q))
    r.push({"id": "old", "question": "q", "created_at": clock.now() - 301})
    w.step()
    val, opts = r.store["pilot:result:old"]
    assert json.loads(val) == {"status": "expired"}
    assert list(opts) == ["EX", 3600]
    assert not called


def test_malformed_job_dropped():
    r = FakeRedis()
    w, clock, h = make(r)
    for bad in ["{not json", "[1,2]", json.dumps({"question": "no id"}),
                json.dumps({"id": "x"})]:
        r.push(bad)
        w.step()  # must not raise
    assert not [k for k in r.store if k.startswith("pilot:result:")]
    assert r.queue == []
    assert any("malformed" in line.lower() for line in h.lines)
    # worker still serves a good job afterwards
    r.push({"id": "ok", "question": "q", "created_at": clock.now()})
    w.step()
    assert json.loads(r.store["pilot:result:ok"][0])["status"] == "done"


def test_heartbeat_refreshed_while_idle():
    r = FakeRedis()
    w, clock, _ = make(r)
    t0 = clock.now()
    w.step()
    first = r.sets("pilot:worker:heartbeat")
    assert len(first) == 1
    assert first[0][3:] == ("EX", 30), first[0]
    assert float(first[0][2]) == t0
    # idle loops: 1 s sleep each; within 10 s no extra heartbeat
    for _ in range(5):
        w.step()
    assert len(r.sets("pilot:worker:heartbeat")) == 1
    for _ in range(6):
        w.step()
    beats = r.sets("pilot:worker:heartbeat")
    assert len(beats) >= 2
    # never more than 10 s between beats
    times = [float(b[2]) for b in beats]
    assert all(b - a <= 10 for a, b in zip(times, times[1:])), times


def test_idle_sleeps_one_second():
    r = FakeRedis()
    w, clock, _ = make(r)
    t0 = clock.now()
    w.step()
    assert clock.now() - t0 == 1


def test_question_text_not_logged():
    secret = "SECRETQUESTIONTEXT por que"

    def boom_on_secret(q):
        raise RuntimeError("fail")

    for ans in (FakeResult, boom_on_secret):
        r = FakeRedis()
        w, clock, h = make(r, answer=ans)
        r.push({"id": "j9", "question": secret, "created_at": clock.now()})
        w.step()
        joined = "\n".join(h.lines)
        assert "SECRETQUESTIONTEXT" not in joined
        assert "j9" in joined
    r = FakeRedis()
    w, clock, h = make(r)
    r.push({"id": "j10", "question": secret, "created_at": clock.now()})
    w.step()
    joined = "\n".join(h.lines)
    assert "vector" in joined and "42" in joined and "done" in joined


def test_one_job_per_step_in_order():
    seen = []

    def ans(q):
        seen.append(q)
        return FakeResult(q)

    r = FakeRedis()
    w, clock, _ = make(r, answer=ans)
    for i in range(2):
        r.push({"id": f"i{i}", "question": f"q{i}", "created_at": clock.now()})
    w.step()
    assert seen == ["q0"]
    w.step()
    assert seen == ["q0", "q1"]


def test_run_stops_on_stop():
    r = FakeRedis()
    w, clock, _ = make(r)
    orig = w.step
    n = []

    def counting():
        n.append(1)
        orig()
        if len(n) == 3:
            w.stop()

    w.step = counting
    w.run()
    assert len(n) == 3


def test_upstash_client_protocol_and_errors():
    calls = []

    class Resp:
        def __init__(self, payload, status=200):
            self.payload, self.status_code = payload, status

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError("http")

        def json(self):
            return self.payload

    payloads = [Resp({"result": "v"}), Resp({"error": "ERR bad"})]

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append((url, json, headers, timeout))
        return payloads.pop(0)

    c = pw.UpstashRedis("https://x.upstash.io", "tok", post=fake_post)
    assert c.execute("RPOP", "pilot:jobs") == "v"
    assert calls[0] == ("https://x.upstash.io", ["RPOP", "pilot:jobs"],
                        {"Authorization": "Bearer tok"}, 10)
    try:
        c.execute("RPOP", "k")
    except pw.RedisError as e:
        assert "ERR bad" in str(e)
    else:
        raise AssertionError("expected RedisError")


def test_transient_error_does_not_kill_loop():
    class Flaky(FakeRedis):
        def __init__(self):
            super().__init__()
            self.fail = True

        def execute(self, *cmd):
            if self.fail:
                self.fail = False
                raise pw.RedisError("transient")
            return super().execute(*cmd)

    r = Flaky()
    w, clock, h = make(r)
    w.step()  # must not raise
    w.step()
    assert any("transient" in line for line in h.lines)


def _run_all() -> int:
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {name}: {type(exc).__name__}: {exc}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(_run_all())
