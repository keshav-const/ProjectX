"""Short transactions for the fixture queue. Execution happens outside SQL."""
import hashlib
import json
import re
import uuid

from .contracts import JobRequest, JobView, Event
from .postgres_intake import canonical_owner, transaction
from .store import Conflict, NotFound, MAX_ACTIVE_PER_OWNER, MAX_ACTIVE_TOTAL, MAX_ATTEMPTS

CAPACITY_LOCK = 70849002
LEASE_SECONDS = 1800  # 2 revisions * 5 attempts * 120s plus setup and cleanup


def record_artifact(db, digest, size):
    db.execute("""INSERT INTO projectx.artifacts(digest,byte_count) VALUES (%s,%s)
                  ON CONFLICT DO NOTHING""", (digest,size))
    if not db.execute("SELECT 1 FROM projectx.artifacts WHERE digest=%s AND byte_count=%s",
                      (digest,size)).fetchone():
        raise Conflict("Artifact metadata conflict")


def view(row):
    return JobView(**{**row, "id":row["id"].hex, "artifact_sha256":row["artifact_digest"],
                      "created_at":row["created_at"].timestamp(), "updated_at":row["updated_at"].timestamp()})


def event(db, row, kind):
    db.execute("""INSERT INTO projectx.job_events(job_id,status,attempt,kind)
                  VALUES (%s,%s,%s,%s)""", (row["id"],row["status"],row["attempt"],kind))
    return view(row)


def owned(db, owner, job_id, *, lock=False):
    if not canonical_owner(owner) or not re.fullmatch("[a-f0-9]{32}",job_id):
        raise NotFound()
    row = db.execute("SELECT * FROM projectx.jobs WHERE owner_id=%s AND id=%s" +
                     (" FOR UPDATE" if lock else ""), (owner,job_id)).fetchone()
    if not row:
        raise NotFound()
    return row


def capacity(db, owner):
    counts = db.execute("""SELECT count(*) AS total,count(*) FILTER(WHERE owner_id=%s) AS mine
        FROM projectx.jobs WHERE status IN ('queued','running')""", (owner,)).fetchone()
    if counts["mine"] >= MAX_ACTIVE_PER_OWNER or counts["total"] >= MAX_ACTIVE_TOTAL:
        raise Conflict("Queue capacity reached")


class PostgresJobs:
    def __init__(self, dsn, artifacts):
        self.dsn, self.artifacts = dsn, artifacts

    def create(self, owner, idem, request):
        if not canonical_owner(owner):
            raise NotFound()
        data = json.dumps(request.model_dump(),sort_keys=True,separators=(",",":"))
        digest = hashlib.sha256(data.encode()).hexdigest()
        with transaction(self.dsn) as db:
            db.execute("SELECT pg_advisory_xact_lock(%s)",(CAPACITY_LOCK,))
            existing = db.execute("SELECT * FROM projectx.jobs WHERE owner_id=%s AND idempotency_key=%s",
                                  (owner,idem)).fetchone()
            if existing:
                if existing["request_hash"] != digest:
                    raise Conflict("Idempotency key already used for different inputs")
                return view(existing), False
            capacity(db,owner)
            row = db.execute("""INSERT INTO projectx.jobs(owner_id,idempotency_key,request,request_hash,fixture)
                VALUES (%s,%s,%s,%s,%s) RETURNING *""",(owner,idem,data,digest,request.fixture)).fetchone()
            return event(db,row,"submitted"), True

    def get(self, owner, job_id):
        with transaction(self.dsn) as db:
            return view(owned(db,owner,job_id))

    def list(self, owner):
        if not canonical_owner(owner):
            return []
        with transaction(self.dsn) as db:
            return [view(row) for row in db.execute("""SELECT * FROM projectx.jobs WHERE owner_id=%s
                ORDER BY created_at DESC,id DESC LIMIT 50""",(owner,))]

    def events(self, owner, job_id, after=0):
        with transaction(self.dsn) as db:
            owned(db,owner,job_id)
            return [Event(**row) for row in db.execute("""SELECT sequence,status,kind,attempt,
                extract(epoch from occurred_at)::float8 AS occurred_at FROM projectx.job_events
                WHERE job_id=%s AND sequence>%s ORDER BY sequence LIMIT 100""",(job_id,after))]

    def cancel(self, owner, job_id):
        with transaction(self.dsn) as db:
            row = owned(db,owner,job_id,lock=True)
            if row["cancel_requested"] or row["status"] not in ("queued","running"):
                return view(row)
            queued = row["status"] == "queued"
            updated = db.execute("""UPDATE projectx.jobs SET cancel_requested=true,status=%s,
                updated_at=clock_timestamp() WHERE id=%s RETURNING *""",
                ("cancelled" if queued else "running",job_id)).fetchone()
            return event(db,updated,"cancelled" if queued else "cancel_requested")

    def retry(self, owner, job_id):
        with transaction(self.dsn) as db:
            db.execute("SELECT pg_advisory_xact_lock(%s)",(CAPACITY_LOCK,))
            row = owned(db,owner,job_id,lock=True)
            if row["status"] != "failed" or row["attempt"] >= MAX_ATTEMPTS:
                raise Conflict("Only failed jobs below the attempt limit may be retried")
            capacity(db,owner)
            updated = db.execute("""UPDATE projectx.jobs SET status='queued',error_code=NULL,
                updated_at=clock_timestamp() WHERE id=%s RETURNING *""",(job_id,)).fetchone()
            return event(db,updated,"retry_queued")

    def claim(self):
        with transaction(self.dsn) as db:
            row = db.execute("""SELECT * FROM projectx.jobs WHERE status='queued'
                ORDER BY created_at,id LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
            if not row:
                return None
            request = JobRequest.model_validate(row["request"])
            token = uuid.uuid4()
            db.execute("""INSERT INTO projectx.job_attempts(job_id,attempt_number,claim_token,status)
                VALUES (%s,%s,%s,'running')""",(row["id"],row["attempt"]+1,token))
            updated = db.execute("""UPDATE projectx.jobs SET status='running',attempt=attempt+1,
                claim_token=%s,lease_until=clock_timestamp()+make_interval(secs=>%s),
                updated_at=clock_timestamp() WHERE id=%s RETURNING *""",(token,LEASE_SECONDS,row["id"])).fetchone()
            event(db,updated,"claimed")
            return row["id"].hex,token.hex,request

    def cancelled(self, job_id, claim):
        with transaction(self.dsn) as db:
            return not db.execute("""SELECT 1 FROM projectx.jobs WHERE id=%s AND claim_token=%s
                AND status='running' AND NOT cancel_requested AND lease_until>clock_timestamp()""",
                (job_id,claim)).fetchone()

    def finish(self, job_id, claim, *, verdict=None, artifact_sha256=None, error_code=None):
        size = None
        if artifact_sha256 and not error_code:
            data = self.artifacts.read(artifact_sha256)
            if json.loads(data).get("verdict") != verdict:
                raise ValueError("Evidence verdict mismatch")
            size = len(data)
        with transaction(self.dsn) as db:
            row = db.execute("""SELECT * FROM projectx.jobs WHERE id=%s AND claim_token=%s
                AND status='running' AND lease_until>clock_timestamp() FOR UPDATE""",(job_id,claim)).fetchone()
            if not row:
                raise Conflict("Stale worker claim")
            if row["cancel_requested"]:
                status,verdict,artifact_sha256,error_code = "cancelled",None,None,None
            elif error_code:
                status,verdict,artifact_sha256 = "failed",None,None
            elif size and verdict in ("reproduced","inconclusive","not_reproduced"):
                status = "completed"
                record_artifact(db,artifact_sha256,size)
            else:
                raise ValueError("A completed job requires evidence")
            updated = db.execute("""UPDATE projectx.jobs SET status=%s,verdict=%s,artifact_digest=%s,
                error_code=%s,claim_token=NULL,lease_until=NULL,updated_at=clock_timestamp()
                WHERE id=%s AND claim_token=%s AND lease_until>clock_timestamp() RETURNING *""",
                (status,verdict,artifact_sha256,error_code,job_id,claim)).fetchone()
            if not updated:
                raise Conflict("Expired worker claim")
            db.execute("""UPDATE projectx.job_attempts SET status=%s,finished_at=clock_timestamp()
                WHERE job_id=%s AND claim_token=%s""",(status,job_id,claim))
            return event(db,updated,status)

    def recover_interrupted(self):
        with transaction(self.dsn) as db:
            rows = db.execute("""SELECT * FROM projectx.jobs WHERE status='running' AND
                lease_until<=clock_timestamp() ORDER BY id FOR UPDATE SKIP LOCKED""").fetchall()
            for row in rows:
                db.execute("""UPDATE projectx.job_attempts SET status='interrupted',finished_at=clock_timestamp()
                    WHERE job_id=%s AND claim_token=%s""",(row["id"],row["claim_token"]))
                updated = db.execute("""UPDATE projectx.jobs SET status=CASE WHEN cancel_requested
                    THEN 'cancelled' ELSE 'failed' END,error_code=CASE WHEN cancel_requested THEN NULL
                    ELSE 'worker_interrupted' END,claim_token=NULL,lease_until=NULL,updated_at=clock_timestamp()
                    WHERE id=%s RETURNING *""",(row["id"],)).fetchone()
                event(db,updated,"interrupted")
            return len(rows)
