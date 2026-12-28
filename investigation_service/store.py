"""Durable local queue; transactions protect state and owner-scoped access.

SQLite is for a single-host service, not a distributed scheduler.
A worker must hold the separate process lease before claiming/recovering jobs.
"""
from contextlib import contextmanager
import hashlib
import json
import re
from pathlib import Path
import sqlite3
import time
import uuid

from .contracts import JobRequest, JobView, Event

MAX_ATTEMPTS = 3
MAX_ACTIVE_PER_OWNER = 5
MAX_ACTIVE_TOTAL = 100

class NotFound(Exception): pass
class Conflict(Exception): pass

class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
              id TEXT PRIMARY KEY, owner TEXT NOT NULL, request TEXT NOT NULL,
              fixture TEXT NOT NULL, idem TEXT NOT NULL, request_hash TEXT NOT NULL,
              status TEXT NOT NULL CHECK(status IN ('queued','running','completed','failed','cancelled')),
              verdict TEXT, attempt INTEGER NOT NULL DEFAULT 0,
              cancel_requested INTEGER NOT NULL DEFAULT 0,
              claim TEXT, artifact_sha256 TEXT, error_code TEXT,
              created_at REAL NOT NULL, updated_at REAL NOT NULL,
              UNIQUE(owner, idem)
            );
            CREATE INDEX IF NOT EXISTS jobs_queue ON jobs(status, created_at, id);
            CREATE INDEX IF NOT EXISTS jobs_owner ON jobs(owner, created_at, id);
            CREATE TABLE IF NOT EXISTS events (
              sequence INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL REFERENCES jobs(id),
              status TEXT NOT NULL, kind TEXT NOT NULL, attempt INTEGER NOT NULL, occurred_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS events_job ON events(job_id, sequence);
            """)
    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def transaction(self):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def _get(self, db, job_id, owner=None):
        row = db.execute("SELECT * FROM jobs WHERE id=?" + (" AND owner=?" if owner is not None else ""),
                         (job_id, owner) if owner is not None else (job_id,)).fetchone()
        if row is None: raise NotFound()
        return row

    @staticmethod
    def view(row):
        return JobView(**dict(row))

    @staticmethod
    def _event(db, row, kind):
        db.execute("INSERT INTO events(job_id,status,kind,attempt,occurred_at) VALUES(?,?,?,?,?)",
                   (row["id"], row["status"], kind, row["attempt"], time.time()))

    def _capacity(self, db, owner):
        if db.execute("SELECT COUNT(*) FROM jobs WHERE owner=? AND status IN ('queued','running')", (owner,)).fetchone()[0] >= MAX_ACTIVE_PER_OWNER:
            raise Conflict("Owner queue capacity reached")
        if db.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0] >= MAX_ACTIVE_TOTAL:
            raise Conflict("Queue capacity reached")

    def create(self, owner, idem, request: JobRequest):
        data = json.dumps(request.model_dump(), sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(data.encode()).hexdigest()
        with self.transaction() as db:
            existing = db.execute("SELECT * FROM jobs WHERE owner=? AND idem=?", (owner, idem)).fetchone()
            if existing:
                if existing["request_hash"] != digest: raise Conflict("Idempotency key already used for different inputs")
                return self.view(existing), False
            self._capacity(db, owner)
            now, job_id = time.time(), uuid.uuid4().hex
            db.execute("""INSERT INTO jobs(id,owner,request,fixture,idem,request_hash,status,created_at,updated_at)
                          VALUES(?,?,?,?,?,?,'queued',?,?)""",
                       (job_id, owner, data, request.fixture, idem, digest, now, now))
            row = self._get(db, job_id)
            self._event(db, row, "submitted")
            return self.view(row), True

    def get(self, owner, job_id):
        with self.connect() as db: return self.view(self._get(db, job_id, owner))

    def list(self, owner):
        with self.connect() as db:
            return [self.view(r) for r in db.execute("SELECT * FROM jobs WHERE owner=? ORDER BY created_at DESC,id DESC LIMIT 50", (owner,))]

    def events(self, owner, job_id, after=0):
        with self.connect() as db:
            self._get(db, job_id, owner)
            return [Event(**dict(r)) for r in db.execute("SELECT sequence,status,kind,attempt,occurred_at FROM events WHERE job_id=? AND sequence>? ORDER BY sequence LIMIT 100", (job_id, after))]

    def cancel(self, owner, job_id):
        with self.transaction() as db:
            row = self._get(db, job_id, owner)
            if row["status"] in ("completed", "failed", "cancelled"): return self.view(row)
            if row["cancel_requested"]: return self.view(row)
            status = "cancelled" if row["status"] == "queued" else "running"
            db.execute("UPDATE jobs SET status=?,cancel_requested=1,updated_at=? WHERE id=?", (status,time.time(),job_id))
            new = self._get(db, job_id)
            self._event(db,new,"cancelled" if status == "cancelled" else "cancel_requested")
            return self.view(new)

    def retry(self, owner, job_id):
        with self.transaction() as db:
            row = self._get(db, job_id, owner)
            if row["status"] != "failed" or row["attempt"] >= MAX_ATTEMPTS:
                raise Conflict("Only failed jobs below the attempt limit may be retried")
            self._capacity(db, owner)
            db.execute("UPDATE jobs SET status='queued',cancel_requested=0,claim=NULL,error_code=NULL,updated_at=? WHERE id=?", (time.time(),job_id))
            new = self._get(db,job_id)
            self._event(db,new,"retry_queued")
            return self.view(new)

    def claim(self):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created_at,id LIMIT 1").fetchone()
            if row is None: return None
            claim = uuid.uuid4().hex
            db.execute("UPDATE jobs SET status='running',attempt=attempt+1,claim=?,updated_at=? WHERE id=?", (claim,time.time(),row["id"]))
            new = self._get(db,row["id"])
            self._event(db,new,"claimed")
            return new["id"], claim, JobRequest.model_validate_json(new["request"])

    def cancelled(self, job_id, claim):
        with self.connect() as db:
            row = self._get(db, job_id)
            return row["status"] != "running" or row["claim"] != claim or bool(row["cancel_requested"])

    def finish(self, job_id, claim, *, verdict=None, artifact_sha256=None, error_code=None):
        with self.transaction() as db:
            row = self._get(db,job_id)
            if row["status"] != "running" or row["claim"] != claim: raise Conflict("Stale worker claim")
            if row["cancel_requested"]:
                status, verdict, artifact_sha256, error_code = "cancelled", None, None, None
            elif error_code:
                status, verdict, artifact_sha256 = "failed", None, None
            elif verdict in ("reproduced","not_reproduced","inconclusive") and isinstance(artifact_sha256,str) and re.fullmatch(r"[a-f0-9]{64}",artifact_sha256):
                status = "completed"
            else: raise ValueError("A completed job requires evidence")
            db.execute("UPDATE jobs SET status=?,verdict=?,artifact_sha256=?,error_code=?,claim=NULL,updated_at=? WHERE id=?",
                       (status,verdict,artifact_sha256,error_code,time.time(),job_id))
            new = self._get(db,job_id)
            self._event(db,new,status)
            return self.view(new)

    def recover_interrupted(self):
        """Only under exclusive single-worker lease; no automatic evidence-free retry."""
        with self.transaction() as db:
            rows = db.execute("SELECT * FROM jobs WHERE status='running'").fetchall()
            for row in rows:
                status = "cancelled" if row["cancel_requested"] else "failed"
                db.execute("UPDATE jobs SET status=?,claim=NULL,error_code=?,updated_at=? WHERE id=?",
                           (status,None if status=="cancelled" else "worker_interrupted",time.time(),row["id"]))
                self._event(db,self._get(db,row["id"]),"interrupted")
            return len(rows)
