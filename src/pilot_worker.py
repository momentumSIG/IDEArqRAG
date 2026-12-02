"""Queue worker for the Vercel pilot chat (Upstash Redis REST <-> answer()).

Protocol (see odd/tasks/vercel-pilot.md S6):
  * Vercel LPUSHes JSON ``{"id", "question", "created_at"}`` to ``pilot:jobs``.
  * This worker RPOPs (non-blocking, 1 s sleep when idle), one job at a time.
  * Result ``pilot:result:<id>`` = JSON with ``status`` done|error|expired, EX 3600.
  * Heartbeat ``pilot:worker:heartbeat`` = unix time, EX 30, refreshed <= 10 s.

Credentials come from ``UPSTASH_REDIS_REST_URL`` / ``UPSTASH_REDIS_REST_TOKEN``.
Logs never contain question text. Run: ``python -m src.pilot_worker``.
"""
from __future__ import annotations

import json
import logging
import os
import signal
import threading
import time
from typing import Any, Callable, Optional

JOBS_KEY = "pilot:jobs"
RESULT_PREFIX = "pilot:result:"
HEARTBEAT_KEY = "pilot:worker:heartbeat"
RESULT_TTL = 3600
HEARTBEAT_TTL = 30
HEARTBEAT_EVERY = 10
JOB_MAX_AGE = 300
IDLE_SLEEP = 1
HTTP_TIMEOUT = 10

log = logging.getLogger("pilot_worker")


class RedisError(Exception):
    """Upstash returned an ``error`` field or the HTTP call failed."""


class UpstashRedis:
    """Minimal Upstash REST client: POST a JSON command array, return ``result``."""

    def __init__(self, url: str, token: str, post: Optional[Callable] = None):
        self.url = url
        self._headers = {"Authorization": f"Bearer {token}"}
        if post is None:
            import requests

            post = requests.post
        self._post = post

    def execute(self, *cmd: Any) -> Any:
        try:
            resp = self._post(self.url, json=list(cmd), headers=self._headers,
                              timeout=HTTP_TIMEOUT)
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:  # noqa: BLE001 - network/HTTP, includes token-free msg
            raise RedisError(f"{type(exc).__name__}: {exc}") from None
        if isinstance(payload, dict) and payload.get("error"):
            raise RedisError(str(payload["error"]))
        return payload.get("result") if isinstance(payload, dict) else None


class PilotWorker:
    def __init__(self, redis, answer: Callable[[str], Any], *,
                 clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep,
                 logger: Optional[logging.Logger] = None):
        self.redis = redis
        self.answer = answer
        self.clock = clock
        self.sleep = sleep
        self.log = logger or log
        self._stop = threading.Event()
        self._last_beat: Optional[float] = None
        self._beat_lock = threading.Lock()

    def stop(self, *_args) -> None:
        self._stop.set()

    # -- heartbeat ---------------------------------------------------------
    def _beat(self, force: bool = False) -> None:
        with self._beat_lock:
            now = self.clock()
            if not force and self._last_beat is not None \
                    and now - self._last_beat < HEARTBEAT_EVERY:
                return
            try:
                self.redis.execute("SET", HEARTBEAT_KEY, str(now), "EX", HEARTBEAT_TTL)
                self._last_beat = now
            except RedisError as exc:
                self.log.warning("heartbeat failed: %s", exc)

    # -- job handling ------------------------------------------------------
    def _write(self, job_id: str, payload: dict) -> None:
        self.redis.execute("SET", RESULT_PREFIX + job_id, json.dumps(payload),
                           "EX", RESULT_TTL)

    def _handle(self, raw: str) -> None:
        try:
            job = json.loads(raw)
            job_id = job["id"]
            question = job["question"]
            created = float(job.get("created_at", self.clock()))
            if not isinstance(job_id, str) or not isinstance(question, str):
                raise TypeError("id/question must be strings")
        except (ValueError, KeyError, TypeError) as exc:
            self.log.warning("malformed job dropped (%s)", type(exc).__name__)
            return

        if self.clock() - created > JOB_MAX_AGE:
            self._write(job_id, {"status": "expired"})
            self.log.info("job=%s status=expired", job_id)
            return

        try:
            result = self.answer(question)
            payload = dict(result.to_dict())
            payload["status"] = "done"
            route, latency = result.route, result.latency_ms
        except Exception as exc:  # noqa: BLE001 - never leave a job unanswered
            self._write(job_id, {"status": "error",
                                 "error": f"{type(exc).__name__}: {exc}"})
            self.log.error("job=%s status=error error=%s", job_id, type(exc).__name__)
            return
        self._write(job_id, payload)
        self.log.info("job=%s route=%s latency_ms=%s status=done", job_id, route, latency)

    def step(self) -> None:
        """One loop iteration: heartbeat, poll, handle at most one job."""
        self._beat()
        try:
            raw = self.redis.execute("RPOP", JOBS_KEY)
        except RedisError as exc:
            self.log.warning("poll failed, retrying: %s", exc)
            self.sleep(IDLE_SLEEP)
            return
        if raw is None:
            self.sleep(IDLE_SLEEP)
            return
        try:
            self._handle(raw)
        except RedisError as exc:
            self.log.warning("result write failed: %s", exc)

    def run(self, heartbeat_thread: bool = False) -> None:
        """Loop until stop(). With ``heartbeat_thread`` the heartbeat also
        keeps beating during a long generation."""
        self._beat(force=True)
        if heartbeat_thread:
            def _beater():
                while not self._stop.wait(HEARTBEAT_EVERY / 2):
                    self._beat()

            threading.Thread(target=_beater, daemon=True).start()
        self.log.info("worker started")
        while not self._stop.is_set():
            self.step()
        self.log.info("worker stopped")


def main() -> int:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    url = os.environ.get("UPSTASH_REDIS_REST_URL")
    token = os.environ.get("UPSTASH_REDIS_REST_TOKEN")
    if not url or not token:
        log.error("UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN not set")
        return 2
    from src.answer import answer  # lazy: heavy deps, absent in unit tests

    worker = PilotWorker(UpstashRedis(url, token), answer)
    signal.signal(signal.SIGTERM, worker.stop)
    signal.signal(signal.SIGINT, worker.stop)
    worker.run(heartbeat_thread=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
