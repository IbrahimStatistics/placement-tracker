"""Public filter metadata endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.placement import MetaResponse
from app.services.meta_service import get_meta

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/meta", response_model=MetaResponse, summary="Get available filter metadata")
def read_meta(db: Session = Depends(get_db)) -> MetaResponse:
    """Return deduplicated and sorted batches, branches, companies, and offer types."""
    return get_meta(db)
