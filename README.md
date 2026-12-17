# College Placement Tracker

A production-minded college placement tracking application built from scratch with a decoupled React + Vite frontend (coming in Phase 3) and FastAPI + SQLAlchemy + PostgreSQL backend.

> **Current status:** Phase 1 (Database & Core Read API) implemented.

## Architecture & Repository Structure

```text
placement-tracker/
├── api/                         # Independent FastAPI backend
│   ├── app/
│   │   ├── core/                # Environment settings, URL normalization, error handlers
│   │   ├── models/              # SQLAlchemy ORM models (placements)
│   │   ├── routers/             # HTTP route handlers (/health, /api/meta, /api/stats, /api/students, /api/student)
│   │   ├── schemas/             # Pydantic v2 request/response contracts
│   │   ├── services/            # Business logic, student identity, compensation parser, and queries
│   │   ├── database.py          # Synchronous SQLAlchemy engine & session dependency
│   │   └── main.py              # FastAPI app factory & CORS configuration
│   ├── migrations/              # Alembic schema migrations (0001, 0002)
│   ├── scripts/                 # Local development sample data seed script
│   ├── tests/                   # Pytest unit and PostgreSQL integration suite
│   ├── alembic.ini
│   └── requirements.txt
├── app/                         # Independent Vite + React frontend (Phase 3+)
├── .env.example                 # Safe environment variable template
├── .gitignore
└── README.md
```

### Separation of Responsibilities
- **Routers** (`api/app/routers/`) validate HTTP inputs and return Pydantic response schemas.
- **Services** (`api/app/services/`) encapsulate student identity, compensation parsing, grouping, filtering, statistics, and roster placement-share logic.
- **Models & Migrations** (`api/app/models/`, `api/migrations/`) manage the single-table PostgreSQL `placements` schema with explicit constraints, indexes, and incremental Alembic revisions.

## Database Design & Business Rules

### Offers vs. Students (`placements` Table)
Each row in `placements` represents **one individual placement offer**, never a deduplicated student. A student who receives multiple offers has multiple rows in `placements`.

### Composite Student Identity (`student_key`)
Because some placement records lack an enrollment number (`enrollment_no IS NULL`), all student grouping, distinct-student counting, and student-detail lookups use one consistent composite identity rule (`app/services/student_identity.py`):

- When `enrollment_no` is **not `NULL`**: `enr:<enrollment_no>` (e.g. `enr:00199900001`, preserving leading zeros as strings).
- When `enrollment_no` is **`NULL`**: `name:<trimmed_lowercase_name>` (e.g. `name:john doe`, equivalent to `name:{name.strip().lower()}` in Python and `'name:' || lower(btrim(name))` in PostgreSQL).

How this applies across the API:
- **Students without enrollment numbers:** Records with `enrollment_no IS NULL` whose trimmed, lowercased names match are grouped as the same student across `GET /api/students`, `GET /api/stats`, and `GET /api/student`.
- **`total_offers`:** Counts individual placement rows.
- **`total_placed_students`:** Counts `DISTINCT student_key` across all matching placement records (so students without enrollment numbers are included rather than silently dropped).
- **`students_with_multiple_offers`:** Counts distinct `student_key` groups having more than one matching placement record.
- **`by_company[*].students_count`:** Also uses `COUNT(DISTINCT student_key)`.
- **Representative offer selection (`GET /api/students`):** Selects one representative offer per `student_key` matching active filters (`post_date DESC NULLS LAST, id DESC`), while `total_offers` reflects that student's total offers across the entire table.

### Compensation Model & Parsing (`parse_compensation`)
The `placements` table stores four nullable compensation columns:

| Column | Type | Purpose |
|---|---|---|
| `compensation_raw` | `TEXT` | Exact original compensation string preserved verbatim |
| `comp_min_lpa` | `NUMERIC(10, 2)` | Lower bound normalized to LPA |
| `comp_max_lpa` | `NUMERIC(10, 2)` | Upper bound normalized to LPA |
| `comp_period` | `TEXT` | `annual`, `monthly`, or `unknown` |

`parse_compensation(raw)` in `api/app/services/compensation.py` normalizes raw compensation text into `(comp_min_lpa, comp_max_lpa, comp_period)`:
- **Annual single & range values** (e.g. `4.25 LPA`, `4.25 - 5.75 LPA`): stored directly in LPA with `comp_period = "annual"`. Single values set `comp_min_lpa == comp_max_lpa`.
- **Monthly single & range stipends** (e.g. `25K / month`, `3K - 21K / month`): annualized over 12 months and converted to LPA (`monthly_inr * 12 / 100000`), with `comp_period = "monthly"`. For example, `25K / month` becomes `3.00` LPA (`25,000 * 12 / 100,000`), and `3K - 21K / month` becomes `(0.36, 2.52, "monthly")`.
- **Missing or ambiguous values** (`Not found`, `-`, blank/`None`, unitless numbers without `LPA`/`month`, inverted ranges, or unparseable text): return `(None, None, "unknown")` without inventing values or guessing periods.

### Package & Roster Statistics Policy (`GET /api/stats`)
- **Annual-only package statistics:** `average_package`, `median_package`, and `highest_package` consider **only** records where `comp_period = 'annual'`, `comp_min_lpa IS NOT NULL`, `comp_max_lpa IS NOT NULL`, and `needs_check = false`. Monthly stipends and `unknown`-period records are excluded.
- **Range policy:** For annual ranges, `average_package` and `median_package` use the range midpoint `(comp_min_lpa + comp_max_lpa) / 2` (calculated in SQL via `AVG` and `PERCENTILE_CONT(0.5)`), while `highest_package` uses the upper bound `MAX(comp_max_lpa)` so the top end of a reported annual band is preserved.
- **Official roster size (`ROSTER_SIZES_JSON`):** Supplied via environment JSON keyed by graduation batch (e.g. `{"2023-27": 240}`). Placement share returns unavailable (`null` / `placement_share_available: false`) when a batch has no configured roster size, when unfiltered batches include an unconfigured batch, or when filtering by `branch` (since rosters are batch-level).

### Student Detail Endpoint (`GET /api/student?key=<composite key>`)
- Accepts the URL-encoded composite `student_key` exposed by `GET /api/students` (`enr:<enrollment_no>` or `name:<normalized_name>`) via the `key` query parameter (e.g. `/api/student?key=name%3Ajohn%20doe`).
- `name:` lookups are case-insensitive and whitespace-trimmed (e.g. `/api/student?key=name%3A%20%20JOHN%20DOE%20%20` resolves to `name:john doe`).
- Returns the student profile (`student_key`, `enrollment_no`, `name`, `branch`, `batch`, `total_offers`) and every associated placement offer ordered by `post_date` descending (`post_date DESC NULLS LAST, id DESC`), or HTTP `404` if no matching student exists.

### Inspected Source Workbook Mapping (`USARD Placements Import FINAL 17 Dec 2026.xlsx`)
Inspection of the 10-column `Placed students` worksheet (295 data rows) mapped the source columns as follows:

| # | Workbook Column | Database Column(s) | Observed Data Nuances |
|---|---|---|---|
| A | `Enrollment No` | `enrollment_no` | 11-digit strings with leading zeros; 31 rows contain `'Not found'` (mapped to `NULL`, grouped via `name:` fallback) |
| B | `Name` | `name` | Non-empty student names; minor casing/whitespace/spelling variations observed |
| C | `Branch` | `branch` | `AI-ML`, `IIoT`, `AI-DS`, `A&R`, plus 5 rows `'Not found'` (`NULL` via `normalize_branch`, same rule as `Enrollment No`) |
| D | `Batch` | `batch` | `2021-25`, `2022-26`, `2023-27`, plus 1 row `'Not found'` (`NULL` via `normalize_batch`, same rule as `Enrollment No`) |
| E | `Company` | `company` | 54 distinct company names |
| F | `Role` | `role` | 51 role names plus 75 rows `'Not stated'` (`NULL`) |
| G | `Expected Compensation` | `compensation_raw`, `comp_min_lpa`, `comp_max_lpa`, `comp_period` | Single LPA (`'8 LPA'`), LPA ranges (`'4.25 - 5.75 LPA'`), monthly stipends (`'25K / month'`, `'3K - 21K / month'`), and 53 `'Not found'` |
| H | `Confidence` | `confidence` | `High`, `Medium-High`, `Medium`, `Low-Medium`, `Low`, `None` |
| I | `Compensation Source` | `compensation_source` | Source notes plus 35 rows `'-'` (`NULL`) |
| J | `Post Date` | `post_date` | Mix of `DD-MM-YYYY` and 42 month-year strings (`MM-YYYY`, e.g. `'11-2024'`) |
| — | *(not in workbook)* | `offer_type` | Not present in the 10-column workbook (`NULL` unless supplied) |
| — | *(derived/admin)* | `needs_check` | Boolean flag for unverified or incomplete records |

## Environment Variables

Copy `.env.example` to `.env` in `placement-tracker/` and configure:

- `ENV`: `development`, `production`, or `test`
- `DATABASE_URL`: PostgreSQL connection string (`postgres://` and `postgresql://` are automatically normalized to `postgresql+psycopg://`)
- `TEST_DATABASE_URL`: Separate PostgreSQL database URL used by `pytest`
- `CORS_ORIGINS`: Comma-separated origins (must be exact Netlify origin in `production`; wildcards and `localhost` are rejected in production)
- `ROSTER_SIZES_JSON`: JSON object mapping batch strings to positive integer eligible student counts

## Local Setup & Commands (Phase 1)

1. **Ensure PostgreSQL databases** (`placement_tracker` and `placement_tracker_test`) are running locally on port `5432`.
2. **Create `.env`** from `.env.example`:
   ```powershell
   Copy-Item .env.example .env
   ```
3. **Create Python virtual environment and install dependencies:**
   ```powershell
   cd api
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
4. **Run Alembic migrations:**
   ```powershell
   python -m alembic upgrade head
   ```
5. **Seed synthetic sample data:**
   ```powershell
   python scripts/seed.py --reset
   ```
6. **Start the FastAPI development server:**
   ```powershell
   python -m uvicorn app.main:app --reload --port 8000
   ```
   OpenAPI documentation is available at `http://127.0.0.1:8000/docs`.
7. **Run backend tests:**
   ```powershell
   python -m pytest -v
   ```

## Deployment Notes (Target Free Tiers)
- **Neon PostgreSQL (Free):** 1 GB storage per project, 100 CU-hours/month, automatic scale-to-zero after ~5 minutes of idle (~300–500ms wake latency), built-in PgBouncer pooler. Engine uses `pool_pre_ping=True`, `pool_recycle=300`, `pool_size=5`, `max_overflow=5` to handle idle wakeups and connection limits gracefully.
- **Render Web Service (Free):** 512 MB RAM, 0.1 CPU, spins down after 15 minutes of inactivity (~1 min cold start), ephemeral filesystem. All persistence stays in Neon PostgreSQL.
- **Netlify (Free):** Static SPA hosting (300 monthly credits on newer accounts or 100 GB bandwidth legacy), serving the Phase 3+ Vite bundle with exact origin CORS on the API.
