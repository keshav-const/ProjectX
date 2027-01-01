"""Internal FastAPI boundary. Only registered synthetic jobs may be submitted."""
import re
import os
import asyncio
import logging
import time
import uuid
import json
from typing import Literal
from pathlib import Path
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Query
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import ValidationError

from .auth import verify
from .artifacts import Artifacts
from .github_intake import Inbox, Grant, configured_grants
from .index_repository import IndexStore
from .config import bind_storage, configured_root, configured_secret, private_root
from .contracts import JobRequest, JobView, Event
from .store import Store, Conflict, NotFound

IDEMPOTENCY = re.compile(r"[A-Za-z0-9_-]{8,128}")
MAX_BODY = 4096
log=logging.getLogger(__name__)

async def bounded_body(request: Request, limit=MAX_BODY):
    body=bytearray()
    async for data in request.stream():
        if len(body)+len(data)>limit: raise HTTPException(413,"Request too large")
        body.extend(data)
    return bytes(body)

def create_app(root: Path, secret: bytes, *, github_grants: list[Grant] | None=None, webhook_secret: bytes | None=None, intake_only: bool=False, postgres_dsn: str | None=None) -> FastAPI:
    if len(secret)<32: raise ValueError("Service signing secret must have at least 32 bytes")
    root=private_root(root)
    bind_storage(root,postgres_dsn is not None)
    artifacts=Artifacts(root)
    if postgres_dsn is None:
        store=Store(root/"jobs.db")
        inbox=Inbox(store,github_grants or [],webhook_secret)
        indexes=IndexStore(inbox,artifacts)
    else:
        from .postgres_intake import PostgresInbox, PostgresIndexes, transaction
        from .postgres_jobs import PostgresJobs
        with transaction(postgres_dsn) as db:
            db.execute("SELECT delivery_id FROM projectx.webhook_deliveries LIMIT 0")
            if not intake_only:
                db.execute("SELECT id FROM projectx.jobs LIMIT 0")
        store=PostgresJobs(postgres_dsn,artifacts)
        inbox=PostgresInbox(postgres_dsn,github_grants or [],webhook_secret)
        indexes=PostgresIndexes(inbox,artifacts)
    app=FastAPI(title="ProjectX internal investigation API",version="1.0",docs_url=None,redoc_url=None,openapi_url=None)

    if postgres_dsn is not None:
        from psycopg import Error
        @app.exception_handler(Error)
        async def database_unavailable(request, exc):
            return JSONResponse({"detail":"Persistence unavailable"},status_code=503)

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        request_id=uuid.uuid4().hex
        started=time.monotonic()
        response=await call_next(request)
        response.headers["X-Request-ID"]=request_id
        route=getattr(request.scope.get("route"),"path","unmatched")
        log.info("api_request id=%s method=%s route=%s status=%d elapsed_ms=%d",
                 request_id,request.method,route,response.status_code,(time.monotonic()-started)*1000)
        return response

    def identity(authorization: str | None=Header(default=None)) -> str:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401,"Service identity required")
        try: return verify(secret,authorization[7:])
        except ValueError: raise HTTPException(401,"Invalid service identity") from None

    @app.exception_handler(NotFound)
    async def not_found(request, exc):
        return JSONResponse({"detail":"Investigation not found"},status_code=404)

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail":str(exc)},status_code=409)

    @app.get("/health")
    def health():
        return {"status":"ok","execution":"disabled" if intake_only else "trusted-fixtures-only"}

    @app.post("/v1/jobs",response_model=JobView,status_code=202)
    async def submit(request: Request, owner: str=Depends(identity), idempotency_key: str | None=Header(default=None)):
        if intake_only:raise HTTPException(403,"Execution disabled in hosted acceptance")
        if not idempotency_key or not IDEMPOTENCY.fullmatch(idempotency_key):
            raise HTTPException(400,"Valid Idempotency-Key required")
        if request.headers.get("content-type","").split(";")[0]!="application/json":
            raise HTTPException(415,"JSON required")
        body=await bounded_body(request)
        try: specification=JobRequest.model_validate_json(body)
        except ValidationError: raise HTTPException(422,"Invalid or unsupported job specification") from None
        job,created=await asyncio.to_thread(store.create,owner,idempotency_key,specification)
        return JSONResponse(job.model_dump(),status_code=202 if created else 200)

    @app.get("/v1/jobs",response_model=list[JobView])
    def jobs(owner: str=Depends(identity)):
        if intake_only: return []
        return store.list(owner)

    @app.get("/v1/jobs/{job_id}",response_model=JobView)
    def get(job_id: str, owner: str=Depends(identity)):
        if intake_only: raise NotFound()
        return store.get(owner,job_id)

    @app.get("/v1/jobs/{job_id}/events",response_model=list[Event])
    def events(job_id: str, after: int=Query(default=0,ge=0),owner: str=Depends(identity)):
        if intake_only: raise NotFound()
        return store.events(owner,job_id,after)

    @app.get("/v1/jobs/{job_id}/stream")
    async def stream(job_id: str, request: Request, after: int=Query(default=0,ge=0),
                     last_event_id: str | None=Header(default=None),owner: str=Depends(identity)):
        if intake_only: raise NotFound()
        store.get(owner,job_id)
        if last_event_id is not None:
            if not re.fullmatch(r"[0-9]{1,18}",last_event_id):raise HTTPException(400,"Invalid event cursor")
            after=max(after,int(last_event_id))
        async def generate():
            cursor=after
            for _ in range(60):
                if await request.is_disconnected():return
                items=await asyncio.to_thread(store.events,owner,job_id,cursor)
                for event in items:
                    cursor=event.sequence
                    yield f"id: {cursor}\nevent: transition\ndata: {event.model_dump_json()}\n\n"
                job=await asyncio.to_thread(store.get,owner,job_id)
                if job.status in ("completed","failed","cancelled") and len(items)<100:
                    yield f"event: terminal\ndata: {job.model_dump_json()}\n\n"
                    return
                if not items: yield ": heartbeat\n\n"
                await asyncio.sleep(0.25)
        return StreamingResponse(generate(),media_type="text/event-stream",
                                 headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})

    @app.post("/v1/jobs/{job_id}/cancel",response_model=JobView)
    def cancel(job_id: str, owner: str=Depends(identity)):
        if intake_only:raise HTTPException(403,"Execution disabled in hosted acceptance")
        return store.cancel(owner,job_id)

    @app.post("/v1/jobs/{job_id}/retry",response_model=JobView,status_code=202)
    def retry(job_id: str, owner: str=Depends(identity)):
        if intake_only:raise HTTPException(403,"Execution disabled in hosted acceptance")
        return store.retry(owner,job_id)

    @app.get("/v1/jobs/{job_id}/artifact")
    def artifact(job_id: str, owner: str=Depends(identity)):
        if intake_only: raise NotFound()
        job=store.get(owner,job_id)
        if job.status!="completed" or not job.artifact_sha256: raise NotFound()
        try: data=artifacts.read(job.artifact_sha256)
        except (OSError,ValueError): raise HTTPException(503,"Evidence unavailable or integrity check failed") from None
        return Response(data,media_type="application/json",headers={"X-Artifact-SHA256":job.artifact_sha256,"Cache-Control":"no-store"})

    @app.post("/v1/github/webhook")
    async def webhook(request: Request, x_hub_signature_256: str=Header(default=""),
                      x_github_delivery: str=Header(default=""), x_github_event: str=Header(default="")):
        if webhook_secret is None: raise HTTPException(404,"GitHub intake disabled")
        data=await bounded_body(request,256*1024)
        try: item,created=await asyncio.to_thread(inbox.accept,data,x_hub_signature_256,x_github_delivery,x_github_event)
        except PermissionError: raise HTTPException(403,"Webhook or repository not authorized") from None
        except ValueError: raise HTTPException(422,"Unsupported or malformed event") from None
        return JSONResponse({"accepted":item is not None,"new":created},status_code=202)

    @app.get("/v1/github/inbox")
    def github_inbox(owner: str=Depends(identity)):
        return inbox.list(owner)

    @app.get("/v1/github/inbox/{delivery}/context")
    def context(delivery: str, role: Literal["base","head"]="head", q: str=Query(min_length=1,max_length=120),
                owner: str=Depends(identity)):
        if intake_only and postgres_dsn is not None: raise NotFound()
        try: return indexes.context(owner,delivery,role,q)
        except (OSError,ValueError):raise HTTPException(503,"Index integrity check failed") from None

    if postgres_dsn is not None and not intake_only:
        from investigation_planner.reviews import inspect, decide

        @app.get("/v1/fixture-reviews/{review_id}")
        def review(review_id: str, response: Response, owner: str=Depends(identity)):
            response.headers["Cache-Control"]="no-store"
            return inspect(postgres_dsn,owner,review_id)

        @app.post("/v1/fixture-reviews/{review_id}")
        async def review_decision(review_id: str, request: Request, owner: str=Depends(identity)):
            if request.headers.get("content-type","").split(";")[0]!="application/json":
                raise HTTPException(415,"JSON required")
            try:
                def unique_fields(pairs):
                    if len(dict(pairs))!=len(pairs):
                        raise ValueError()
                    return dict(pairs)
                data=json.loads(await bounded_body(request,256),object_pairs_hook=unique_fields)
                if (not isinstance(data,dict) or set(data)!={"manifest_digest","decision"}
                    or not isinstance(data["manifest_digest"],str)
                    or not re.fullmatch("[a-f0-9]{64}",data["manifest_digest"])
                    or data["decision"] not in ("approve","reject")):
                    raise ValueError()
            except (ValueError,UnicodeError):
                raise HTTPException(422,"Invalid review decision") from None
            return await asyncio.to_thread(decide,postgres_dsn,owner,review_id,
                                           data["manifest_digest"],data["decision"])

    return app

def app_from_env():
    backend=os.getenv("PROJECTX_PERSISTENCE","legacy")
    if backend not in ("legacy","postgres"):
        raise ValueError("Unknown service persistence backend")
    dsn=os.environ["PROJECTX_INTAKE_DATABASE_URL"] if backend=="postgres" else None
    return create_app(configured_root(),configured_secret(),github_grants=configured_grants(),postgres_dsn=dsn,
                      webhook_secret=os.environ.get("PROJECTX_GITHUB_WEBHOOK_SECRET","").encode() or None,
                      intake_only=os.environ.get("PROJECTX_INTAKE_ONLY")=="1")
