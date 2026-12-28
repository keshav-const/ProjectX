"""Versioned job contracts. Remote callers cannot submit executable code or paths."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

JobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
Verdict = Literal["reproduced", "not_reproduced", "inconclusive"]
Fixture = Literal["payment-python", "payment-typescript"]

class JobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    fixture: Fixture
    repeats: int = Field(default=2, ge=2, le=5)
    timeout_seconds: float = Field(default=15.0, ge=0.1, le=120)

class JobView(BaseModel):
    id: str
    fixture: Fixture
    status: JobStatus
    verdict: Verdict | None = None
    attempt: int
    cancel_requested: bool
    artifact_sha256: str | None = None
    error_code: str | None = None
    created_at: float
    updated_at: float

class Event(BaseModel):
    sequence: int
    status: JobStatus
    kind: str
    attempt: int
    occurred_at: float
