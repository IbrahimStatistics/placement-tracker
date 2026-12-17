"""Administrator authentication and Excel import endpoints (Phase 2 Checkpoint 1)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Path, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import (
    clear_login_failures,
    create_admin_token,
    enforce_login_rate_limit,
    get_client_ip,
    record_failed_login,
    require_admin,
    verify_admin_key,
)
from app.database import get_db
from app.schemas.admin import (
    AdminLoginRequest,
    AdminLoginResponse,
    AdminPlacementItem,
    AdminPlacementsListResponse,
    AdminPlacementSortField,
    AdminSortDirection,
    ImportResponse,
    PlacementUpdateRequest,
)
from app.services.admin_placements_service import (
    delete_placement,
    list_admin_placements,
    update_placement,
)
from app.services.import_service import (
    MAX_IMPORT_BYTES,
    ImportBadWorkbookError,
    ImportHeaderMismatchError,
    ImportPayloadTooLargeError,
    ImportTransactionError,
    ImportUnsupportedFileError,
    ImportValidationBlockedError,
    process_workbook_import,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.post("/login", response_model=AdminLoginResponse, summary="Authenticate administrator key")
def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AdminLoginResponse:
    """Exchange a valid administrator key for an HS256 JWT bearer token."""
    client_ip = get_client_ip(request)
    enforce_login_rate_limit(client_ip)

    if not verify_admin_key(payload.admin_key, settings):
        record_failed_login(client_ip)
        raise HTTPException(
            status_code=401,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )

    clear_login_failures(client_ip)
    token, expires_in = create_admin_token(settings)
    return AdminLoginResponse(access_token=token, expires_in=expires_in)


@router.post(
    "/import",
    response_model=ImportResponse,
    summary="Preview (dry_run) or commit a 10-column .xlsx placement workbook import",
)
def admin_import_workbook(
    file: UploadFile = File(..., description="10-column .xlsx placement export"),
    dry_run: bool = Form(default=True, description="Validate and preview without database writes"),
    duplicates: Literal["skip", "include"] = Form(
        default="skip",
        description="Whether to skip matching duplicates or include them in insertion",
    ),
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ImportResponse | JSONResponse:
    """Validate workbook headers/rows, detect duplicates, and optionally bulk-insert."""
    raw_bytes = file.file.read(MAX_IMPORT_BYTES + 1)
    try:
        return process_workbook_import(
            db=db,
            file_bytes=raw_bytes,
            filename=file.filename,
            dry_run=dry_run,
            duplicates_mode=duplicates,
        )
    except ImportUnsupportedFileError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except ImportPayloadTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ImportHeaderMismatchError as exc:
        return JSONResponse(
            status_code=422,
            content={
                "detail": exc.reason,
                "expected_headers": exc.expected_headers,
                "actual_headers": exc.actual_headers,
            },
        )
    except ImportValidationBlockedError as exc:
        return JSONResponse(
            status_code=422,
            content={
                "detail": exc.detail,
                **exc.response.model_dump(mode="json"),
            },
        )
    except ImportBadWorkbookError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ImportTransactionError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get(
    "/placements",
    response_model=AdminPlacementsListResponse,
    summary="List placement records for admin management",
)
def admin_list_placements(
    limit: int = Query(default=25, ge=1, le=100, description="Page size (1-100)"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    q: str | None = Query(
        default=None,
        max_length=120,
        description="Case-insensitive search across name, enrollment_no, company, and role",
    ),
    batch: str | None = Query(default=None, max_length=32, description="Filter by batch"),
    branch: str | None = Query(default=None, max_length=100, description="Filter by branch"),
    company: str | None = Query(default=None, max_length=200, description="Filter by company"),
    needs_check: bool | None = Query(default=None, description="Filter by verification flag"),
    sort: AdminPlacementSortField = Query(
        default=AdminPlacementSortField.updated_at,
        description="Whitelisted sort column",
    ),
    dir: AdminSortDirection = Query(
        default=AdminSortDirection.desc,
        description="Sort direction (asc or desc)",
    ),
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminPlacementsListResponse:
    """Return one server-side filtered, sorted, and paginated slice of placements."""
    return list_admin_placements(
        db=db,
        limit=limit,
        offset=offset,
        q=q,
        batch=batch,
        branch=branch,
        company=company,
        needs_check=needs_check,
        sort=sort,
        direction=dir,
    )


@router.patch(
    "/placements/{id}",
    response_model=AdminPlacementItem,
    summary="Partially update an existing placement record",
)
def admin_patch_placement(
    payload: PlacementUpdateRequest,
    id: int = Path(..., ge=1, description="Placement record ID"),
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminPlacementItem:
    """Update editable fields, recomputing parsed compensation when compensation_raw changes."""
    updated = update_placement(db=db, placement_id=id, payload=payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="Placement not found")
    return updated


@router.delete(
    "/placements/{id}",
    status_code=204,
    summary="Permanently delete a placement record",
)
def admin_delete_placement(
    id: int = Path(..., ge=1, description="Placement record ID"),
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    """Hard-delete a placement record by ID."""
    deleted = delete_placement(db=db, placement_id=id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Placement not found")
    return Response(status_code=204)
