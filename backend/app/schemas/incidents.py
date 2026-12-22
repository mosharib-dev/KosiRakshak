import uuid
from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["low", "medium", "high"]


class VerifyIn(BaseModel):
    decision: Literal["verified", "rejected", "needs_info"]
    # Required (and checked in the service) for "verified": a coordinator must set severity.
    severity: Severity | None = None
    notes: str | None = Field(default=None, max_length=2000)


class StatusIn(BaseModel):
    status: Literal["pending", "under_review", "verified", "rejected", "resolved"]
    # Required for "rejected" and "resolved" (the reason or resolution is recorded).
    notes: str | None = Field(default=None, max_length=2000)


class NoteIn(BaseModel):
    text: str = Field(min_length=2, max_length=2000)


class ClassifyIn(BaseModel):
    text: str = Field(min_length=5, max_length=2000)


class AssignIn(BaseModel):
    relief_request_id: uuid.UUID
    volunteer_id: uuid.UUID
    notes: str | None = Field(default=None, max_length=1000)


class ReliefPatchIn(BaseModel):
    status: Literal["open", "in_progress", "fulfilled", "closed"]
    resolution_notes: str | None = Field(default=None, max_length=2000)

