"""FastAPI application entrypoint."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.routers import admin, batches, companies, health, meta, stats, students


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title="Placement Tracker API",
        description="College placement tracking REST API backed by PostgreSQL.",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    register_exception_handlers(application)

    application.include_router(health.router)
    application.include_router(meta.router)
    application.include_router(batches.router)
    application.include_router(companies.router)
    application.include_router(stats.router)
    application.include_router(students.router)
    application.include_router(admin.router)

    return application


app = create_app()
