"""Pydantic v2 request and response schemas for placement read endpoints."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

SortField = Literal[
    "name",
    "enrollment_no",
    "branch",
    "batch",
    "company",
    "role",
    "expected_compensation",
    "post_date",
    "offer_count",
]
SortDirection = Literal["asc", "desc"]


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
    enrollment_no: str | None
    name: str
    branch: str | None
    batch: str | None
    company: str
    role: str | None
    expected_compensation: float | None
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

    enrollment_no: str | None
    name: str
    branch: str | None
    batch: str | None
    company: str
    role: str | None
    expected_compensation: float | None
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
