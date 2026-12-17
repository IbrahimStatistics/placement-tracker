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
│   │   ├── routers/             # HTTP route handlers (/health, /api/meta, /api/stats, /api/students)
│   │   ├── schemas/             # Pydantic v2 request/response contracts
│   │   ├── services/            # Business logic, grouping, and aggregation queries
│   │   ├── database.py          # Synchronous SQLAlchemy engine & session dependency
│   │   └── main.py              # FastAPI app factory & CORS configuration
│   ├── migrations/              # Alembic schema migrations
│   ├── scripts/                 # Local development sample data seed script
│   ├── tests/                   # Pytest integration suite against PostgreSQL
│   ├── alembic.ini
│   └── requirements.txt
├── app/                         # Independent Vite + React frontend (Phase 3+)
├── .env.example                 # Safe environment variable template
├── .gitignore
└── README.md
```

### Separation of Responsibilities
- **Routers** (`api/app/routers/`) validate HTTP inputs and return Pydantic response schemas.
- **Services** (`api/app/services/`) encapsulate grouping, filtering, compensation statistics, and roster placement-share logic.
- **Models & Migrations** (`api/app/models/`, `api/migrations/`) manage the single-table PostgreSQL `placements` schema with explicit constraints and indexes.

## Database Design & Workbook Mapping

Each row in `placements` represents **one individual placement offer**, never a deduplicated student. Students are grouped dynamically by `enrollment_no` (preserved strictly as a string so leading zeros are never lost).

### Compensation & Calculation Policy
- **`expected_compensation` units:** All numeric values are stored in **LPA (Lakhs Per Annum)** as `NUMERIC(10, 2)`.
- **Package statistics (`average_package`, `median_package`, `highest_package`):** Computed strictly from records where `expected_compensation IS NOT NULL` AND `needs_check = false`.
- **Counts (`total_offers`, `total_placed_students`, `by_company`, `recent_placements`):** Computed across all placement rows in scope. Distinct students are counted via `COUNT(DISTINCT enrollment_no)`.
- **Official roster size (`ROSTER_SIZES_JSON`):** Supplied via environment JSON keyed by graduation batch (e.g. `{"2023-27": 240}`). Placement share returns unavailable (`null` / `placement_share_available: false`) when a batch has no configured roster size, when unfiltered batches include an unconfigured batch, or when filtering by `branch` (since rosters are batch-level).

### Inspected Source Workbook Mapping (`USARD Placements Import FINAL 17 Dec 2026.xlsx`)
Inspection of the 10-column `Placed students` worksheet (295 data rows) revealed the following exact source columns and data nuances to be finalized before Phase 2 import implementation:

| # | Workbook Column | Database Column | Observed Data Nuances |
|---|---|---|---|
| A | `Enrollment No` | `enrollment_no` | 11-digit strings with leading zeros; 31 rows contain `'Not found'` (mapped to `NULL`, `needs_check=true`) |
| B | `Name` | `name` | Non-empty student names; minor spelling variation observed across multi-offer entries |
| C | `Branch` | `branch` | `AI-ML`, `IIoT`, `AI-DS`, `A&R`, plus 5 rows `'Not found'` (mapped to `NULL`) |
| D | `Batch` | `batch` | `2021-25`, `2022-26`, `2023-27`, plus 1 row `'Not found'` (mapped to `NULL`) |
| E | `Company` | `company` | 54 distinct company names |
| F | `Role` | `role` | 51 role names plus 75 rows `'Not stated'` (mapped to `NULL`) |
| G | `Expected Compensation` | `expected_compensation` | Contains single LPA (`'8 LPA'`), LPA ranges (`'4.25 - 5.75 LPA'`), monthly stipends (`'25K / month'`, `'3K - 21K / month'`), and 53 `'Not found'` |
| H | `Confidence` | `confidence` | `High`, `Medium-High`, `Medium`, `Low-Medium`, `Low`, `None` |
| I | `Compensation Source` | `compensation_source` | Text source notes plus 35 rows `'-'` (mapped to `NULL`) |
| J | `Post Date` | `post_date` | Mix of `DD-MM-YYYY` and 42 month-year strings (`MM-YYYY`, e.g. `'11-2024'`) |
| — | *(not in workbook)* | `offer_type` | Not present in the 10-column workbook; stored as `NULL` unless explicitly supplied/approved |
| — | *(derived/admin)* | `needs_check` | Boolean flag for unverified or incomplete records |

## Environment Variables

Copy `.env.example` to `.env` in `placement-tracker/` and configure:

- `ENV`: `development`, `production`, or `test`
- `DATABASE_URL`: PostgreSQL connection string (`postgres://` and `postgresql://` are automatically normalized to `postgresql+psycopg://`)
- `TEST_DATABASE_URL`: Separate PostgreSQL database URL used by `pytest`
- `CORS_ORIGINS`: Comma-separated origins (must be exact Netlify origin in `production`; wildcards and `localhost` are rejected in production)
- `ROSTER_SIZES_JSON`: JSON object mapping batch strings to positive integer eligible student counts

## Local Setup & Commands (Phase 1)

1. **Create PostgreSQL databases** (`placement_tracker` and `placement_tracker_test`) running locally on port `5432`.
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
