"""Pydantic schemas for admin authentication, Excel import, and placement management."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictStr


class AdminLoginRequest(BaseModel):
    """Admin authentication key payload (rejects missing or non-string fields)."""

    admin_key: StrictStr


class AdminLoginResponse(BaseModel):
    """Issued HS256 JWT bearer token response."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class ImportIssue(BaseModel):
    """Row-level error or non-blocking warning reported by Excel import."""

    row: int
    column: str
    value: str
    message: str


class ImportDuplicateEntry(BaseModel):
    """Duplicate detection entry matching either an existing DB row or earlier file row."""

    row: int
    student_key: str
    company: str
    role: str | None
    post_date: date | None
    existing_id: int | None
    in_file: bool


class ImportPreviewRow(BaseModel):
    """Normalized placement offer preview record."""

    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    student_key: str
    enrollment_no: str | None
    name: str
    branch: str | None
    batch: str | None
    company: str
    role: str | None
    compensation_raw: str | None
    comp_min_lpa: float | None
    comp_max_lpa: float | None
    comp_period: str | None
    confidence: str | None
    compensation_source: str | None
    offer_type: str | None
    post_date: date | None
    needs_check: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ImportBatchCount(BaseModel):
    """Normalized valid row count grouped by graduation batch."""

    batch: str | None
    rows: int


class ImportBranchCount(BaseModel):
    """Normalized valid row count grouped by academic branch."""

    branch: str | None
    rows: int


class ImportResponse(BaseModel):
    """Response contract returned by POST /api/admin/import for dry-run and commit."""

    dry_run: bool
    duplicates_mode: Literal["skip", "include"]
    message: str | None = None
    total_rows: int
    valid_rows: int
    invalid_rows: int
    duplicate_rows: int
    insertable_rows: int
    inserted_rows: int
    skipped_duplicate_rows: int
    date_approximated_rows: int
    unparsed_compensation_rows: int
    total_errors: int
    errors: list[ImportIssue]
    warnings: list[ImportIssue]
    duplicates: list[ImportDuplicateEntry]
    preview: list[ImportPreviewRow]
    by_batch: list[ImportBatchCount]
    by_branch: list[ImportBranchCount]
