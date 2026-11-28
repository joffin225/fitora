"""Single-worker background jobs with stage checkpoints.

* One heavy model at a time (16 GB machines): jobs run strictly one after another.
* Each handler declares its stages and skips the ones already done, so "Retry" resumes from the failed stage.
* Interactive requests (a recommendation you're waiting for) pause the worker between stages.
* On startup, item-processing jobs that were interrupted are re-queued; other interrupted jobs are marked failed.
"""
from __future__ import annotations

import logging
import threading
import time
import traceback
from contextlib import contextmanager
from datetime import datetime
from typing import Callable

from backend import db
from backend.core.errors import NotFound

log = logging.getLogger(__name__)

HANDLERS: dict[str, tuple[list[str], Callable]] = {}
RESUMABLE = {"process_item", "embed_all"}
_wake = threading.Event()
_interactive = 0
_ilock = threading.Lock()
_started = False
state = {"current": None}


def handler(kind: str, stages: list[str]):
    def deco(fn):
        HANDLERS[kind] = (stages, fn)
        return fn
    return deco


@contextmanager
def interactive():
    global _interactive
    with _ilock:
        _interactive += 1
    try:
        yield
    finally:
        with _ilock:
            _interactive -= 1


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def enqueue(kind: str, target_id: int | None = None, params: dict | None = None, dedupe: bool = True) -> int:
    if dedupe:
        existing = db.one("SELECT id FROM jobs WHERE kind=? AND IFNULL(target_id,-1)=IFNULL(?,-1) "
                          "AND status IN ('queued','running')", (kind, target_id))
        if existing:
            return existing["id"]
    stages = HANDLERS[kind][0] if kind in HANDLERS else []
    jid = db.insert("jobs", {"kind": kind, "target_id": target_id, "params": params or {},
                             "stages": [{"name": s, "status": "waiting"} for s in stages]})
    _wake.set()
    return jid


def get(job_id: int) -> dict:
    j = db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not j:
        raise NotFound("Job not found")
    return j


def retry(job_id: int) -> int:
    j = get(job_id)
    return enqueue(j["kind"], j["target_id"], j["params"], dedupe=True)


class Reporter:
    def __init__(self, job: dict):
        self.job = job
        self.stages = job["stages"] or []

    def _save(self, **extra):
        db.update("jobs", self.job["id"], {"stages": self.stages, **extra})

    def stage(self, name: str, status: str, ms: int | None = None):
        for s in self.stages:
            if s["name"] == name:
                s["status"] = status
                if ms is not None:
                    s["ms"] = ms
        self._save(stage=name)

    def progress(self, frac: float | None, message: str = ""):
        db.update("jobs", self.job["id"], {"progress": frac, "message": message})

    def run_stage(self, name: str, fn: Callable, done: Callable[[], bool] | None = None):
        """Run one checkpointed stage (skipped when `done()` says it already completed)."""
        while _interactive:  # let the user's request go first
            time.sleep(0.5)
        if done and done():
            self.stage(name, "skipped")
            return None
        self.stage(name, "running")
        t = time.time()
        try:
            out = fn()
        except Exception:
            self.stage(name, "failed", int((time.time() - t) * 1000))
            raise
        self.stage(name, "done", int((time.time() - t) * 1000))
        return out


def _run(job: dict) -> None:
    stages, fn = HANDLERS[job["kind"]]
    db.update("jobs", job["id"], {"status": "running", "started_at": now(), "error": None})
    state["current"] = job["id"]
    rep = Reporter(db.one("SELECT * FROM jobs WHERE id=?", (job["id"],)))
    try:
        result = fn(job, rep) or {}
        db.update("jobs", job["id"], {"status": "done", "finished_at": now(), "result": result, "progress": 1.0})
    except Exception as e:  # noqa: BLE001
        log.warning("job %s (%s) failed: %s", job["id"], job["kind"], e)
        log.debug(traceback.format_exc())
        db.update("jobs", job["id"], {"status": "failed", "finished_at": now(), "error": str(e)[:800]})
    finally:
        state["current"] = None


def _loop() -> None:
    while True:
        job = db.one("SELECT * FROM jobs WHERE status='queued' ORDER BY id LIMIT 1")
        if not job:
            _wake.wait(10)
            _wake.clear()
            continue
        if job["kind"] not in HANDLERS:
            db.update("jobs", job["id"], {"status": "failed", "error": f"Unknown job kind {job['kind']}"})
            continue
        _run(job)


def recover() -> int:
    stale = db.query("SELECT * FROM jobs WHERE status='running'")
    for j in stale:
        if j["kind"] in RESUMABLE:
            db.update("jobs", j["id"], {"status": "queued"})
        else:
            db.update("jobs", j["id"], {"status": "failed", "error": "Interrupted by a restart. Click Retry.",
                                        "finished_at": now()})
    return len(stale)


def start() -> None:
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_loop, daemon=True, name="fitora-jobs").start()


def run_until_idle(timeout: float = 60) -> None:
    """Tests: process the queue synchronously."""
    end = time.time() + timeout
    while time.time() < end:
        job = db.one("SELECT * FROM jobs WHERE status='queued' ORDER BY id LIMIT 1")
        if not job:
            return
        _run(job)
