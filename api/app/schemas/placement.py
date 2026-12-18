"""Pydantic v2 request and response schemas for placement read endpoints."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict

SortField = Literal[
    "name",
    "enrollment_no",
    "branch",
    "batch",
    "company",
    "role",
    "comp_min_lpa",
    "comp_max_lpa",
    "package",
    "post_date",
    "offer_count",
]
SortDirection = Literal["asc", "desc"]


class CompanySortField(str, Enum):
    """Whitelisted sort keys for GET /api/companies."""

    company = "company"
    offers_count = "offers_count"
    students_count = "students_count"
    latest_post_date = "latest_post_date"


class HealthResponse(BaseModel):
    """Health check response for service and database availability."""

    status: str
    database: str


class MetaResponse(BaseModel):
    """Deduplicated, sorted filter metadata values."""

    batches: list[str]
    branches: list[str]
    companies: list[str]
    offer_types: list[str]


class CompanySummary(BaseModel):
    """Aggregated offer and distinct student counts for a recruiting company."""

    company: str
    offers_count: int
    students_count: int
    roles_count: int
    latest_post_date: date | None


class RecentPlacementItem(BaseModel):
    """Single recent placement offer entry."""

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
    offer_type: str | None
    post_date: date | None
    needs_check: bool


class StatsResponse(BaseModel):
    """Aggregate placement overview statistics for the selected scope."""

    total_offers: int
    total_placed_students: int
    total_companies: int
    students_with_multiple_offers: int
    roster_size: int | None
    placement_share_percentage: float | None
    placement_share_available: bool
    verified_compensation_count: int
    average_package: float | None
    median_package: float | None
    highest_package: float | None
    compensation_unit: str = "LPA"
    by_company: list[CompanySummary]
    recent_placements: list[RecentPlacementItem]


class StudentRow(BaseModel):
    """One-row-per-student summary backed by a deterministic representative offer."""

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
    offer_type: str | None
    post_date: date | None
    needs_check: bool
    total_offers: int
    placement_id: int


class StudentsListResponse(BaseModel):
    """Paginated list of grouped student placement rows."""

    items: list[StudentRow]
    total: int
    limit: int
    offset: int


class PlacementOfferItem(BaseModel):
    """Full individual placement offer record returned inside student detail responses."""

    model_config = ConfigDict(from_attributes=True)

    id: int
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


class StudentDetailResponse(BaseModel):
    """Grouped student profile and complete offer history."""

    student_key: str
    enrollment_no: str | None
    name: str
    branch: str | None
    batch: str | None
    total_offers: int
    offers: list[PlacementOfferItem]


class BatchSummary(BaseModel):
    """Per-batch placement summary with reused roster-size and placement-share logic."""

    batch: str | None
    offers_count: int
    students_count: int
    roster_size: int | None
    placement_share_percentage: float | None
    placement_share_available: bool


class BatchesListResponse(BaseModel):
    """Batch breakdown returned by GET /api/batches."""

    items: list[BatchSummary]


class CompanyListItem(BaseModel):
    """Paginated recruiting company aggregate summary."""

    company: str
    offers_count: int
    students_count: int
    roles_count: int
    latest_post_date: date | None
    batches: list[str]


class CompaniesListResponse(BaseModel):
    """Server-side paginated list returned by GET /api/companies."""

    items: list[CompanyListItem]
    total: int
    limit: int
    offset: int
