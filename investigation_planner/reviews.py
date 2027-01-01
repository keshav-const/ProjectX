"""Persist single-use decisions for compiled-in fixtures on the private service."""
import argparse
import asyncio
import json
import os
from uuid import UUID

from investigation_service.postgres_intake import transaction, canonical_owner
from investigation_service.store import Conflict, NotFound
from .context import digest
from .demo import FIXTURES, FixtureReplay, fixture_repository, run_demo, review_manifest
from .model import plan


def preview(fixture):
    _,_,_,witness,runtime,selector,_ = FIXTURES[fixture]
    with fixture_repository(fixture) as (context,_,_):
        result = asyncio.run(plan(context,FixtureReplay(context,runtime,selector)))
        if result.status != "planned":
            raise ValueError("Planning unavailable")
        return review_manifest(fixture,context,result.proposal)


def create(dsn,owner,fixture):
    from psycopg.types.json import Jsonb
    if not canonical_owner(owner):
        raise NotFound()
    manifest = preview(fixture)
    with transaction(dsn) as db:
        row = db.execute("""INSERT INTO projectx.fixture_reviews(owner_id,fixture,manifest,manifest_digest)
            VALUES (%s,%s,%s,%s) RETURNING id""",(owner,fixture,Jsonb(manifest),digest(manifest))).fetchone()
        return str(row["id"])


def inspect(dsn,owner,review_id):
    if not canonical_owner(owner) or not canonical_owner(review_id):
        raise NotFound()
    with transaction(dsn) as db:
        row = db.execute("""SELECT r.manifest,r.manifest_digest,r.expires_at,d.decision
            FROM projectx.fixture_reviews r LEFT JOIN projectx.fixture_decisions d ON r.id=d.review_id
            WHERE r.owner_id=%s AND r.id=%s""",(owner,review_id)).fetchone()
        if not row:
            raise NotFound()
        if digest(row["manifest"]) != row["manifest_digest"]:
            raise Conflict("Review manifest integrity failure")
        return row


def decide(dsn,owner,review_id,manifest_digest,decision):
    if decision not in ("approve","reject"):
        raise ValueError("Invalid review decision")
    item=inspect(dsn,owner,review_id)
    if item["manifest_digest"]!=manifest_digest:
        raise Conflict("Review digest mismatch")
    with transaction(dsn) as db:
        result=db.execute("""INSERT INTO projectx.fixture_decisions(review_id,owner_id,manifest_digest,decision)
            SELECT id,owner_id,manifest_digest,%s FROM projectx.fixture_reviews
            WHERE id=%s AND owner_id=%s AND manifest_digest=%s AND expires_at>clock_timestamp()
            ON CONFLICT DO NOTHING RETURNING decision,decided_at""",
            (decision,review_id,owner,manifest_digest)).fetchone()
        if not result:
            raise Conflict("Review expired or already decided")
        return result


def consume(dsn,review_id):
    # Reconstruct the exact fixed manifest before reserving the one allowed run.
    with transaction(dsn) as db:
        row=db.execute("""SELECT fixture,manifest_digest FROM projectx.fixture_reviews
            WHERE id=%s""",(review_id,)).fetchone()
    if not row:
        raise NotFound()
    fixture=row["fixture"]
    if digest(preview(fixture)) != row["manifest_digest"]:
        raise Conflict("Current fixture differs from review")
    with transaction(dsn) as db:
        result=db.execute("""INSERT INTO projectx.fixture_redemptions(review_id)
            SELECT r.id FROM projectx.fixture_reviews r JOIN projectx.fixture_decisions d ON r.id=d.review_id
            WHERE r.id=%s AND r.manifest_digest=%s AND d.decision='approve'
                AND r.expires_at>clock_timestamp()
            ON CONFLICT DO NOTHING RETURNING review_id""",(review_id,row["manifest_digest"])).fetchone()
        if not result:
            raise Conflict("Review unavailable for execution")
    return run_demo(fixture,approve_trusted_fixture=True,expected_digest=row["manifest_digest"])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="action",required=True)
    submit=commands.add_parser("prepare")
    submit.add_argument("--owner",type=UUID,required=True)
    submit.add_argument("--fixture",choices=tuple(FIXTURES),required=True)
    commands.add_parser("consume").add_argument("--review",type=UUID,required=True)
    args=parser.parse_args()
    try:
        if os.getenv("PROJECTX_INTAKE_ONLY")=="1":
            raise ValueError()
        dsn=os.environ["PROJECTX_WORKER_DATABASE_URL"]
        if args.action=="prepare":
            print(json.dumps({"review_id":create(dsn,str(args.owner),args.fixture)}))
        else:
            print(json.dumps(consume(dsn,str(args.review))))
    except Exception:
        parser.exit(1,"Review operation refused or unavailable. Check decision and configuration.\n")


if __name__=="__main__":
    main()
