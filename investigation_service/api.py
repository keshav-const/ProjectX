"""Internal FastAPI boundary. Only registered synthetic jobs may be submitted."""
import re
import os
from pathlib import Path
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Query
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError

from .auth import verify
from .artifacts import Artifacts
from .github_intake import Inbox, Grant, configured_grants
from .config import configured_root, configured_secret, private_root
from .contracts import JobRequest, JobView, Event
from .store import Store, Conflict, NotFound

IDEMPOTENCY = re.compile(r"[A-Za-z0-9_-]{8,128}")
MAX_BODY = 4096

async def bounded_body(request: Request, limit=MAX_BODY):
    body=bytearray()
    async for data in request.stream():
        body.extend(data)
        if len(body)>limit: raise HTTPException(413,"Request too large")
    return bytes(body)

def create_app(root: Path, secret: bytes, *, github_grants: list[Grant] | None=None, webhook_secret: bytes | None=None) -> FastAPI:
    if len(secret)<32: raise ValueError("Service signing secret must have at least 32 bytes")
    root=private_root(root)
    store=Store(root/"jobs.db")
    artifacts=Artifacts(root)
    inbox=Inbox(store,github_grants or [],webhook_secret)
    app=FastAPI(title="ProjectX internal investigation API",version="1.0",docs_url=None,redoc_url=None,openapi_url=None)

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
        return {"status":"ok","execution":"trusted-fixtures-only"}

    @app.post("/v1/jobs",response_model=JobView,status_code=202)
    async def submit(request: Request, owner: str=Depends(identity), idempotency_key: str | None=Header(default=None)):
        if not idempotency_key or not IDEMPOTENCY.fullmatch(idempotency_key):
            raise HTTPException(400,"Valid Idempotency-Key required")
        if request.headers.get("content-type","").split(";")[0]!="application/json":
            raise HTTPException(415,"JSON required")
        body=await bounded_body(request)
        try: specification=JobRequest.model_validate_json(body)
        except ValidationError: raise HTTPException(422,"Invalid or unsupported job specification") from None
        job,created=store.create(owner,idempotency_key,specification)
        return JSONResponse(job.model_dump(),status_code=202 if created else 200)

    @app.get("/v1/jobs",response_model=list[JobView])
    def jobs(owner: str=Depends(identity)):
        return store.list(owner)

    @app.get("/v1/jobs/{job_id}",response_model=JobView)
    def get(job_id: str, owner: str=Depends(identity)):
        return store.get(owner,job_id)

    @app.get("/v1/jobs/{job_id}/events",response_model=list[Event])
    def events(job_id: str, after: int=Query(default=0,ge=0),owner: str=Depends(identity)):
        return store.events(owner,job_id,after)

    @app.post("/v1/jobs/{job_id}/cancel",response_model=JobView)
    def cancel(job_id: str, owner: str=Depends(identity)):
        return store.cancel(owner,job_id)

    @app.post("/v1/jobs/{job_id}/retry",response_model=JobView,status_code=202)
    def retry(job_id: str, owner: str=Depends(identity)):
        return store.retry(owner,job_id)

    @app.get("/v1/jobs/{job_id}/artifact")
    def artifact(job_id: str, owner: str=Depends(identity)):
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
        try: item,created=inbox.accept(data,x_hub_signature_256,x_github_delivery,x_github_event)
        except PermissionError: raise HTTPException(403,"Webhook or repository not authorized") from None
        except ValueError: raise HTTPException(422,"Unsupported or malformed event") from None
        return JSONResponse({"accepted":item is not None,"new":created},status_code=202)

    @app.get("/v1/github/inbox")
    def github_inbox(owner: str=Depends(identity)):
        return inbox.list(owner)

    return app

def app_from_env():
    return create_app(configured_root(),configured_secret(),github_grants=configured_grants(),
                      webhook_secret=os.environ.get("PROJECTX_GITHUB_WEBHOOK_SECRET","").encode() or None)
