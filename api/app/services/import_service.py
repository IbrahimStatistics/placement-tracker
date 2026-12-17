"""Excel (.xlsx) placement workbook import service with strict validation and bulk insertion."""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Literal
from zipfile import BadZipFile

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.placement import Placement
from app.schemas.admin import (
    ImportBatchCount,
    ImportBranchCount,
    ImportDuplicateEntry,
    ImportIssue,
    ImportPreviewRow,
    ImportResponse,
)
from app.services.compensation import is_missing_compensation_text, parse_compensation
from app.services.normalization import (
    normalize_batch,
    normalize_branch,
    normalize_enrollment_digits,
    normalize_whitespace,
)
from app.services.student_identity import build_student_key, student_key_sql

MAX_IMPORT_BYTES = 10 * 1024 * 1024
MAX_ERRORS_IN_RESPONSE = 200
MAX_PREVIEW_ROWS = 50
TARGET_WORKSHEET_NAME = "Placed students"
_IMPORT_LOCK_KEY = 742026

EXPECTED_HEADERS: list[str] = [
    "Enrollment No",
    "Name",
    "Branch",
    "Batch",
    "Company",
    "Role",
    "Expected Compensation",
    "Confidence",
    "Compensation Source",
    "Post Date",
]

_BATCH_RE = re.compile(r"^\d{4}-\d{2}$")
_DMY_DATE_RE = re.compile(r"^(\d{1,2})-(\d{1,2})-(\d{4})$")
_MY_DATE_RE = re.compile(r"^(\d{2})-(\d{4})$")
_ALLOWED_CONFIDENCES = frozenset({"High", "Medium-High", "Medium", "Low-Medium", "Low"})
_NULL_ROLE_TOKENS = frozenset({"not stated", "not found"})
_NULL_SOURCE_TOKENS = frozenset({"-", "not found"})


class ImportUnsupportedFileError(Exception):
    """Raised with HTTP 415 when the uploaded file does not have a .xlsx extension."""


class ImportPayloadTooLargeError(Exception):
    """Raised with HTTP 413 when the uploaded file exceeds 10 MB."""


class ImportBadWorkbookError(Exception):
    """Raised with HTTP 422 when the workbook is unreadable, corrupt, or has no data rows."""


class ImportHeaderMismatchError(Exception):
    """Raised with HTTP 422 when row 1 headers fail exact-order matching."""

    def __init__(self, expected_headers: list[str], actual_headers: list[str], reason: str) -> None:
        super().__init__(reason)
        self.expected_headers = expected_headers
        self.actual_headers = actual_headers
        self.reason = reason


class ImportValidationBlockedError(Exception):
    """Raised with HTTP 422 when dry_run=false encounters row-level validation errors."""

    def __init__(self, response: ImportResponse, detail: str) -> None:
        super().__init__(detail)
        self.response = response
        self.detail = detail


class ImportTransactionError(Exception):
    """Raised with HTTP 500 when the bulk insert fails and rolls back."""


def _is_cell_blank(val) -> bool:
    if val is None:
        return True
    if isinstance(val, str):
        return val.strip() == ""
    return False


def _display_value(val) -> str:
    if val is None:
        return ""
    if isinstance(val, (datetime, date)):
        return val.strftime("%d-%m-%Y")
    return str(val)


def _select_worksheet(wb: openpyxl.Workbook):
    if not wb.sheetnames:
        raise ImportBadWorkbookError("Workbook contains no worksheets.")
    if TARGET_WORKSHEET_NAME in wb.sheetnames:
        return wb[TARGET_WORKSHEET_NAME]
    return wb[wb.sheetnames[0]]


def _extract_headers(row_values: tuple) -> list[str]:
    headers = ["" if val is None else str(val).strip() for val in row_values]
    while headers and headers[-1] == "":
        headers.pop()
    return headers


def _parse_enrollment(
    val, row_num: int, errors: list[ImportIssue], warnings: list[ImportIssue]
) -> str | None:
    if _is_cell_blank(val):
        return None
    if isinstance(val, bool):
        errors.append(
            ImportIssue(
                row=row_num,
                column="Enrollment No",
                value=str(val),
                message="Invalid Enrollment No: boolean values are not permitted.",
            )
        )
        return None
    if isinstance(val, int):
        raw_str = str(val)
    elif isinstance(val, float):
        if math.isfinite(val) and val.is_integer():
            raw_str = str(int(val))
        else:
            raw_str = str(val)
    else:
        raw_str = str(val)

    normalized, warning_msg, error_msg = normalize_enrollment_digits(raw_str)
    if error_msg:
        errors.append(
            ImportIssue(
                row=row_num,
                column="Enrollment No",
                value=raw_str.strip(),
                message=error_msg,
            )
        )
        return None
    if warning_msg:
        warnings.append(
            ImportIssue(
                row=row_num,
                column="Enrollment No",
                value=raw_str.strip(),
                message=warning_msg,
            )
        )
    return normalized


def _parse_post_date(val, row_num: int, errors: list[ImportIssue]) -> tuple[date | None, bool]:
    if _is_cell_blank(val):
        return (None, False)

    if isinstance(val, bool) or isinstance(val, (int, float)):
        errors.append(
            ImportIssue(
                row=row_num,
                column="Post Date",
                value=str(val),
                message=f"Invalid Post Date '{val}': expected DD-MM-YYYY, MM-YYYY, or Excel date.",
            )
        )
        return (None, False)

    if isinstance(val, datetime):
        return (val.date(), False)
    if isinstance(val, date):
        return (val, False)

    cleaned = str(val).strip()
    dmy_match = _DMY_DATE_RE.match(cleaned)
    if dmy_match:
        day_s, month_s, year_s = dmy_match.groups()
        try:
            return (date(int(year_s), int(month_s), int(day_s)), False)
        except ValueError:
            errors.append(
                ImportIssue(
                    row=row_num,
                    column="Post Date",
                    value=cleaned,
                    message=f"Invalid calendar date '{cleaned}'.",
                )
            )
            return (None, False)

    my_match = _MY_DATE_RE.match(cleaned)
    if my_match:
        month_s, year_s = my_match.groups()
        try:
            return (date(int(year_s), int(month_s), 1), True)
        except ValueError:
            errors.append(
                ImportIssue(
                    row=row_num,
                    column="Post Date",
                    value=cleaned,
                    message=f"Invalid month-year date '{cleaned}'.",
                )
            )
            return (None, False)

    errors.append(
        ImportIssue(
            row=row_num,
            column="Post Date",
            value=cleaned,
            message=f"Invalid Post Date '{cleaned}': expected DD-MM-YYYY, D-M-YYYY, or MM-YYYY.",
        )
    )
    return (None, False)


def _validate_row(
    row_num: int,
    cells: tuple,
    all_errors: list[ImportIssue],
    all_warnings: list[ImportIssue],
) -> tuple[dict | None, bool, bool]:
    """Validate and normalize one Excel data row.

    Returns ``(normalized_record_dict | None, is_date_approximated, is_unparsed_comp)``.
    """
    padded_cells = tuple(cells[i] if i < len(cells) else None for i in range(10))
    row_errors: list[ImportIssue] = []

    # 1. Enrollment No
    enrollment_no = _parse_enrollment(padded_cells[0], row_num, row_errors, all_warnings)

    # 2. Name (required)
    raw_name = padded_cells[1]
    name: str | None = None
    if _is_cell_blank(raw_name):
        row_errors.append(
            ImportIssue(row=row_num, column="Name", value="", message="Name is required.")
        )
    elif isinstance(raw_name, bool):
        row_errors.append(
            ImportIssue(
                row=row_num,
                column="Name",
                value=str(raw_name),
                message="Name cannot be a boolean.",
            )
        )
    else:
        name = normalize_whitespace(str(raw_name))
        if not name:
            row_errors.append(
                ImportIssue(row=row_num, column="Name", value="", message="Name is required.")
            )

    # 3. Branch (free text; blank or 'Not found' -> NULL)
    raw_branch = padded_cells[2]
    branch = None if _is_cell_blank(raw_branch) else normalize_branch(str(raw_branch))

    # 4. Batch (^\d{4}-\d{2}$, or blank / 'Not found' -> NULL)
    raw_batch = padded_cells[3]
    batch: str | None = None
    if not _is_cell_blank(raw_batch):
        batch_text = normalize_batch(str(raw_batch))
        if batch_text is not None:
            if not _BATCH_RE.match(batch_text):
                row_errors.append(
                    ImportIssue(
                        row=row_num,
                        column="Batch",
                        value=batch_text,
                        message=f"Invalid Batch '{batch_text}': expected YYYY-YY (e.g. 2023-27).",
                    )
                )
            else:
                batch = batch_text

    # 5. Company (required)
    raw_company = padded_cells[4]
    company: str | None = None
    if _is_cell_blank(raw_company):
        row_errors.append(
            ImportIssue(row=row_num, column="Company", value="", message="Company is required.")
        )
    elif isinstance(raw_company, bool):
        row_errors.append(
            ImportIssue(
                row=row_num,
                column="Company",
                value=str(raw_company),
                message="Company cannot be a boolean.",
            )
        )
    else:
        company = normalize_whitespace(str(raw_company))
        if not company:
            row_errors.append(
                ImportIssue(row=row_num, column="Company", value="", message="Company is required.")
            )

    # 6. Role (free text; blank, 'Not stated', or 'Not found' -> NULL)
    raw_role = padded_cells[5]
    role: str | None = None
    if not _is_cell_blank(raw_role):
        cleaned_role = normalize_whitespace(str(raw_role))
        if cleaned_role and cleaned_role.lower() not in _NULL_ROLE_TOKENS:
            role = cleaned_role

    # 7. Expected Compensation
    raw_comp = padded_cells[6]
    compensation_raw = (
        None if _is_cell_blank(raw_comp) else normalize_whitespace(_display_value(raw_comp))
    )
    comp_min_lpa, comp_max_lpa, comp_period = parse_compensation(compensation_raw)
    is_unparsed_comp = False
    if (
        compensation_raw is not None
        and comp_period == "unknown"
        and not is_missing_compensation_text(compensation_raw)
    ):
        is_unparsed_comp = True
        all_warnings.append(
            ImportIssue(
                row=row_num,
                column="Expected Compensation",
                value=compensation_raw,
                message=(
                    f"Compensation '{compensation_raw}' could not be parsed; "
                    "stored raw with unknown period and needs_check=true."
                ),
            )
        )

    # 8. Confidence
    raw_conf = padded_cells[7]
    confidence: str | None = None
    if not _is_cell_blank(raw_conf):
        cleaned_conf = normalize_whitespace(str(raw_conf))
        if cleaned_conf and cleaned_conf.lower() != "none":
            confidence = cleaned_conf
            if confidence not in _ALLOWED_CONFIDENCES:
                all_warnings.append(
                    ImportIssue(
                        row=row_num,
                        column="Confidence",
                        value=confidence,
                        message=(
                            f"Non-standard Confidence value '{confidence}' stored verbatim."
                        ),
                    )
                )

    # 9. Compensation Source (free text; '-', 'Not found', or blank -> NULL)
    raw_source = padded_cells[8]
    compensation_source: str | None = None
    if not _is_cell_blank(raw_source):
        cleaned_source = normalize_whitespace(str(raw_source))
        if cleaned_source and cleaned_source.lower() not in _NULL_SOURCE_TOKENS:
            compensation_source = cleaned_source

    # 10. Post Date
    post_date, is_date_approximated = _parse_post_date(padded_cells[9], row_num, row_errors)

    if row_errors:
        all_errors.extend(row_errors)
        return (None, False, False)

    needs_check = bool(is_date_approximated or is_unparsed_comp)
    student_key = build_student_key(enrollment_no, name)  # type: ignore[arg-type]

    record = {
        "row_number": row_num,
        "student_key": student_key,
        "enrollment_no": enrollment_no,
        "name": name,
        "branch": branch,
        "batch": batch,
        "company": company,
        "role": role,
        "compensation_raw": compensation_raw,
        "comp_min_lpa": comp_min_lpa,
        "comp_max_lpa": comp_max_lpa,
        "comp_period": comp_period,
        "confidence": confidence,
        "compensation_source": compensation_source,
        "offer_type": None,
        "post_date": post_date,
        "needs_check": needs_check,
    }
    return (record, is_date_approximated, is_unparsed_comp)


def _load_existing_duplicates(
    db: Session, student_keys: list[str]
) -> dict[tuple[str, str, str, date | None], int]:
    """Fetch existing matching placements in ONE query for the whole upload."""
    if not student_keys:
        return {}

    key_expr = student_key_sql()
    stmt = (
        select(
            Placement.id,
            key_expr.label("student_key"),
            func.lower(func.btrim(Placement.company)).label("company_norm"),
            func.lower(func.coalesce(func.btrim(Placement.role), "")).label("role_norm"),
            Placement.post_date,
        )
        .where(key_expr.in_(student_keys))
        .order_by(Placement.id.asc())
    )
    existing: dict[tuple[str, str, str, date | None], int] = {}
    for row in db.execute(stmt).all():
        sig = (row.student_key, row.company_norm, row.role_norm, row.post_date)
        existing.setdefault(sig, int(row.id))
    return existing


def _detect_duplicates(
    db: Session, valid_candidates: list[dict]
) -> tuple[list[dict], list[ImportDuplicateEntry]]:
    """Classify duplicates against DB and earlier valid rows within the same workbook."""
    unique_keys = sorted({cand["student_key"] for cand in valid_candidates})
    existing_map = _load_existing_duplicates(db, unique_keys)

    seen_in_file: dict[tuple[str, str, str, date | None], int] = {}
    duplicate_entries: list[ImportDuplicateEntry] = []
    non_duplicate_candidates: list[dict] = []

    for cand in valid_candidates:
        sig = (
            cand["student_key"],
            cand["company"].strip().lower(),
            (cand["role"] or "").strip().lower(),
            cand["post_date"],
        )
        if sig in existing_map:
            duplicate_entries.append(
                ImportDuplicateEntry(
                    row=cand["row_number"],
                    student_key=cand["student_key"],
                    company=cand["company"],
                    role=cand["role"],
                    post_date=cand["post_date"],
                    existing_id=existing_map[sig],
                    in_file=False,
                )
            )
        elif sig in seen_in_file:
            duplicate_entries.append(
                ImportDuplicateEntry(
                    row=cand["row_number"],
                    student_key=cand["student_key"],
                    company=cand["company"],
                    role=cand["role"],
                    post_date=cand["post_date"],
                    existing_id=None,
                    in_file=True,
                )
            )
        else:
            seen_in_file[sig] = cand["row_number"]
            non_duplicate_candidates.append(cand)

    return non_duplicate_candidates, duplicate_entries


def _to_preview_row(cand: dict) -> ImportPreviewRow:
    comp_min = cand["comp_min_lpa"]
    comp_max = cand["comp_max_lpa"]
    return ImportPreviewRow(
        id=None,
        student_key=cand["student_key"],
        enrollment_no=cand["enrollment_no"],
        name=cand["name"],
        branch=cand["branch"],
        batch=cand["batch"],
        company=cand["company"],
        role=cand["role"],
        compensation_raw=cand["compensation_raw"],
        comp_min_lpa=float(comp_min) if isinstance(comp_min, Decimal) else None,
        comp_max_lpa=float(comp_max) if isinstance(comp_max, Decimal) else None,
        comp_period=cand["comp_period"],
        confidence=cand["confidence"],
        compensation_source=cand["compensation_source"],
        offer_type=cand["offer_type"],
        post_date=cand["post_date"],
        needs_check=cand["needs_check"],
        created_at=None,
        updated_at=None,
    )


def _to_insert_dict(cand: dict) -> dict:
    return {
        "enrollment_no": cand["enrollment_no"],
        "name": cand["name"],
        "branch": cand["branch"],
        "batch": cand["batch"],
        "company": cand["company"],
        "role": cand["role"],
        "compensation_raw": cand["compensation_raw"],
        "comp_min_lpa": cand["comp_min_lpa"],
        "comp_max_lpa": cand["comp_max_lpa"],
        "comp_period": cand["comp_period"],
        "confidence": cand["confidence"],
        "compensation_source": cand["compensation_source"],
        "offer_type": cand["offer_type"],
        "post_date": cand["post_date"],
        "needs_check": cand["needs_check"],
    }


def process_workbook_import(
    db: Session,
    *,
    file_bytes: bytes,
    filename: str | None,
    dry_run: bool,
    duplicates_mode: Literal["skip", "include"],
) -> ImportResponse:
    """Parse, strictly validate, detect duplicates, and optionally bulk-insert placements."""
    if not filename or not filename.lower().endswith(".xlsx"):
        raise ImportUnsupportedFileError("Unsupported file type: only .xlsx uploads are allowed.")

    if len(file_bytes) > MAX_IMPORT_BYTES:
        raise ImportPayloadTooLargeError("Uploaded file exceeds the 10 MB size limit.")

    if not file_bytes:
        raise ImportBadWorkbookError("Uploaded workbook file is empty.")

    try:
        wb = openpyxl.load_workbook(BytesIO(file_bytes), data_only=True, read_only=True)
    except (BadZipFile, InvalidFileException, EOFError, OSError, KeyError, ValueError) as exc:
        raise ImportBadWorkbookError("Unreadable or corrupted .xlsx workbook.") from exc

    try:
        ws = _select_worksheet(wb)
        row_iter = ws.iter_rows(values_only=True)
        try:
            header_tuple = next(row_iter)
        except StopIteration as exc:
            raise ImportBadWorkbookError("Workbook is empty and has no header row.") from exc

        actual_headers = _extract_headers(header_tuple)
        if actual_headers != EXPECTED_HEADERS:
            reason = (
                "Workbook headers do not match the expected 10-column contract in exact order."
            )
            raise ImportHeaderMismatchError(
                expected_headers=list(EXPECTED_HEADERS),
                actual_headers=actual_headers,
                reason=reason,
            )

        raw_rows: list[tuple[int, tuple]] = []
        last_non_empty_idx = -1
        for idx, row_tuple in enumerate(row_iter):
            row_num = idx + 2
            raw_rows.append((row_num, row_tuple))
            if any(not _is_cell_blank(cell) for cell in row_tuple):
                last_non_empty_idx = idx
    finally:
        wb.close()

    if last_non_empty_idx < 0:
        raise ImportBadWorkbookError("Workbook contains no data rows.")

    data_rows = raw_rows[: last_non_empty_idx + 1]
    total_rows = len(data_rows)

    all_errors: list[ImportIssue] = []
    all_warnings: list[ImportIssue] = []
    valid_candidates: list[dict] = []
    invalid_rows = 0
    date_approximated_rows = 0
    unparsed_compensation_rows = 0

    for row_num, row_tuple in data_rows:
        if all(_is_cell_blank(cell) for cell in row_tuple):
            invalid_rows += 1
            all_errors.append(
                ImportIssue(
                    row=row_num,
                    column="Row",
                    value="",
                    message=f"Blank row found inside data range at Excel row {row_num}.",
                )
            )
            continue

        record, is_date_approx, is_unparsed = _validate_row(
            row_num, row_tuple, all_errors, all_warnings
        )
        if record is None:
            invalid_rows += 1
        else:
            valid_candidates.append(record)
            if is_date_approx:
                date_approximated_rows += 1
            if is_unparsed:
                unparsed_compensation_rows += 1

    valid_rows = len(valid_candidates)

    if dry_run or invalid_rows > 0:
        non_dup, duplicate_entries = _detect_duplicates(db, valid_candidates)
        duplicate_rows = len(duplicate_entries)
        insertable_candidates = valid_candidates if duplicates_mode == "include" else non_dup
        insertable_rows = len(insertable_candidates)
        skipped_duplicate_rows = 0 if duplicates_mode == "include" else duplicate_rows
        batch_counts = Counter(cand["batch"] for cand in valid_candidates)
        branch_counts = Counter(cand["branch"] for cand in valid_candidates)

        message = None
        if duplicates_mode == "include" and duplicate_rows > 0:
            message = f"Duplicates included ({duplicate_rows} duplicate row(s) marked insertable)."

        response = ImportResponse(
            dry_run=dry_run,
            duplicates_mode=duplicates_mode,
            message=message,
            total_rows=total_rows,
            valid_rows=valid_rows,
            invalid_rows=invalid_rows,
            duplicate_rows=duplicate_rows,
            insertable_rows=insertable_rows,
            inserted_rows=0,
            skipped_duplicate_rows=skipped_duplicate_rows,
            date_approximated_rows=date_approximated_rows,
            unparsed_compensation_rows=unparsed_compensation_rows,
            total_errors=len(all_errors),
            errors=all_errors[:MAX_ERRORS_IN_RESPONSE],
            warnings=all_warnings,
            duplicates=duplicate_entries,
            preview=[_to_preview_row(c) for c in insertable_candidates[:MAX_PREVIEW_ROWS]],
            by_batch=[
                ImportBatchCount(batch=b, rows=cnt)
                for b, cnt in sorted(batch_counts.items(), key=lambda kv: (kv[0] is None, kv[0] or ""))
            ],
            by_branch=[
                ImportBranchCount(branch=br, rows=cnt)
                for br, cnt in sorted(
                    branch_counts.items(), key=lambda kv: (kv[0] is None, kv[0] or "")
                )
            ],
        )
        if not dry_run and invalid_rows > 0:
            raise ImportValidationBlockedError(
                response=response,
                detail=f"Import aborted: {invalid_rows} row error(s) found. Nothing was written.",
            )
        return response

    # dry_run=False and invalid_rows=0: serialize duplicate detection + bulk insert atomically.
    try:
        db.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": _IMPORT_LOCK_KEY})
        non_dup, duplicate_entries = _detect_duplicates(db, valid_candidates)
        duplicate_rows = len(duplicate_entries)
        to_insert = valid_candidates if duplicates_mode == "include" else non_dup
        insertable_rows = len(to_insert)
        skipped_duplicate_rows = 0 if duplicates_mode == "include" else duplicate_rows

        if to_insert:
            insert_dicts = [_to_insert_dict(c) for c in to_insert]
            # Multi-row SQLAlchemy Core insert emits one INSERT statement (chunked at 2000 rows
            # to stay well under PostgreSQL's 65,535 bind-parameter ceiling on very large uploads).
            for start in range(0, len(insert_dicts), 2000):
                db.execute(insert(Placement).values(insert_dicts[start : start + 2000]))
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise ImportTransactionError(
            "Database insert failed; transaction rolled back and nothing was written."
        ) from exc

    batch_counts = Counter(cand["batch"] for cand in valid_candidates)
    branch_counts = Counter(cand["branch"] for cand in valid_candidates)

    if duplicates_mode == "include" and duplicate_rows > 0:
        message = (
            f"Committed {insertable_rows} row(s); duplicates were included "
            f"({duplicate_rows} duplicate row(s) inserted)."
        )
    elif duplicates_mode == "include":
        message = f"Committed {insertable_rows} row(s) with duplicates mode set to include."
    else:
        message = f"Committed {insertable_rows} row(s); skipped {skipped_duplicate_rows} duplicate(s)."

    return ImportResponse(
        dry_run=False,
        duplicates_mode=duplicates_mode,
        message=message,
        total_rows=total_rows,
        valid_rows=valid_rows,
        invalid_rows=0,
        duplicate_rows=duplicate_rows,
        insertable_rows=insertable_rows,
        inserted_rows=insertable_rows,
        skipped_duplicate_rows=skipped_duplicate_rows,
        date_approximated_rows=date_approximated_rows,
        unparsed_compensation_rows=unparsed_compensation_rows,
        total_errors=0,
        errors=[],
        warnings=all_warnings,
        duplicates=duplicate_entries,
        preview=[_to_preview_row(c) for c in to_insert[:MAX_PREVIEW_ROWS]],
        by_batch=[
            ImportBatchCount(batch=b, rows=cnt)
            for b, cnt in sorted(batch_counts.items(), key=lambda kv: (kv[0] is None, kv[0] or ""))
        ],
        by_branch=[
            ImportBranchCount(branch=br, rows=cnt)
            for br, cnt in sorted(
                branch_counts.items(), key=lambda kv: (kv[0] is None, kv[0] or "")
            )
        ],
    )
