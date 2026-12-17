"""Pydantic schemas for admin authentication, Excel import, and placement management."""

from __future__ import annotations

import re
from datetime import date, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictBool, StrictStr, field_validator, model_validator

from app.services.normalization import (
    normalize_batch,
    normalize_branch,
    normalize_enrollment_digits,
    normalize_whitespace,
)

_BATCH_RE = re.compile(r"^\d{4}-\d{2}$")
_NULL_ROLE_TOKENS = frozenset({"not stated", "not found"})
_NULL_SOURCE_TOKENS = frozenset({"-", "not found"})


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


class AdminPlacementSortField(str, Enum):
    """Whitelisted sortable columns for GET /api/admin/placements."""

    id = "id"
    name = "name"
    enrollment_no = "enrollment_no"
    branch = "branch"
    batch = "batch"
    company = "company"
    role = "role"
    post_date = "post_date"
    comp_max_lpa = "comp_max_lpa"
    needs_check = "needs_check"
    updated_at = "updated_at"


class AdminSortDirection(str, Enum):
    """Sort direction for admin placement listing."""

    asc = "asc"
    desc = "desc"


class AdminPlacementItem(BaseModel):
    """Placement record item returned by admin list and PATCH endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: int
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
    created_at: datetime
    updated_at: datetime


class AdminPlacementsListResponse(BaseModel):
    """Server-side paginated response for GET /api/admin/placements."""

    items: list[AdminPlacementItem]
    total: int
    limit: int
    offset: int


class PlacementUpdateRequest(BaseModel):
    """Strict partial-update schema for PATCH /api/admin/placements/{id}."""

    model_config = ConfigDict(extra="forbid")

    enrollment_no: str | None = None
    name: str | None = None
    branch: str | None = None
    batch: str | None = None
    company: str | None = None
    role: str | None = None
    compensation_raw: str | None = None
    confidence: str | None = None
    compensation_source: str | None = None
    offer_type: str | None = None
    post_date: date | None = None
    needs_check: StrictBool | None = None

    @field_validator("post_date", mode="before")
    @classmethod
    def _empty_date_to_none(cls, value):
        if value is None:
            return None
        if isinstance(value, (bool, int, float)):
            raise ValueError("Post date must be an ISO date string (YYYY-MM-DD) or null.")
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator(
        "enrollment_no",
        "name",
        "branch",
        "batch",
        "company",
        "role",
        "compensation_raw",
        "confidence",
        "compensation_source",
        "offer_type",
        mode="before",
    )
    @classmethod
    def _require_string_or_none(cls, value):
        if value is not None and not isinstance(value, str):
            raise ValueError("Field must be a string or null.")
        return value

    @model_validator(mode="after")
    def _validate_partial_fields(self) -> "PlacementUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one editable field must be provided.")

        if "enrollment_no" in self.model_fields_set:
            normalized_enr, _warn, err = normalize_enrollment_digits(self.enrollment_no)
            if err:
                raise ValueError(err)
            self.enrollment_no = normalized_enr

        if "name" in self.model_fields_set:
            cleaned_name = normalize_whitespace(self.name)
            if not cleaned_name:
                raise ValueError("Name is required and cannot be blank.")
            if len(cleaned_name) > 200:
                raise ValueError("Name must not exceed 200 characters.")
            self.name = cleaned_name

        if "company" in self.model_fields_set:
            cleaned_company = normalize_whitespace(self.company)
            if not cleaned_company:
                raise ValueError("Company is required and cannot be blank.")
            if len(cleaned_company) > 200:
                raise ValueError("Company must not exceed 200 characters.")
            self.company = cleaned_company

        if "branch" in self.model_fields_set:
            cleaned_branch = normalize_branch(self.branch)
            if cleaned_branch and len(cleaned_branch) > 100:
                raise ValueError("Branch must not exceed 100 characters.")
            self.branch = cleaned_branch

        if "batch" in self.model_fields_set:
            cleaned_batch = normalize_batch(self.batch)
            if cleaned_batch is not None:
                if not _BATCH_RE.match(cleaned_batch):
                    raise ValueError(
                        f"Invalid Batch '{cleaned_batch}': expected YYYY-YY (e.g. 2023-27)."
                    )
                if len(cleaned_batch) > 32:
                    raise ValueError("Batch must not exceed 32 characters.")
            self.batch = cleaned_batch

        if "role" in self.model_fields_set:
            cleaned_role = normalize_whitespace(self.role)
            if cleaned_role and cleaned_role.lower() in _NULL_ROLE_TOKENS:
                cleaned_role = None
            if cleaned_role and len(cleaned_role) > 200:
                raise ValueError("Role must not exceed 200 characters.")
            self.role = cleaned_role

        if "compensation_raw" in self.model_fields_set:
            self.compensation_raw = normalize_whitespace(self.compensation_raw)

        if "confidence" in self.model_fields_set:
            cleaned_conf = normalize_whitespace(self.confidence)
            if cleaned_conf and cleaned_conf.lower() == "none":
                cleaned_conf = None
            if cleaned_conf and len(cleaned_conf) > 32:
                raise ValueError("Confidence must not exceed 32 characters.")
            self.confidence = cleaned_conf

        if "compensation_source" in self.model_fields_set:
            cleaned_src = normalize_whitespace(self.compensation_source)
            if cleaned_src and cleaned_src.lower() in _NULL_SOURCE_TOKENS:
                cleaned_src = None
            self.compensation_source = cleaned_src

        if "offer_type" in self.model_fields_set:
            cleaned_ot = normalize_whitespace(self.offer_type)
            if cleaned_ot and len(cleaned_ot) > 64:
                raise ValueError("Offer Type must not exceed 64 characters.")
            self.offer_type = cleaned_ot

        if "needs_check" in self.model_fields_set and self.needs_check is None:
            raise ValueError("needs_check must be a boolean.")

        return self
