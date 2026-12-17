"""Pytest fixtures backed by a live PostgreSQL test database."""

from __future__ import annotations

import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings, normalize_postgres_url
from app.core.security import reset_login_throttle
from app.database import Base, create_db_engine, get_db
from app.main import app

DEFAULT_TEST_DB_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/placement_tracker_test"


def get_test_database_url() -> str:
    """Resolve and normalize the PostgreSQL URL used for automated tests."""
    raw = os.getenv("TEST_DATABASE_URL", DEFAULT_TEST_DB_URL)
    return normalize_postgres_url(raw)


@pytest.fixture(scope="session")
def test_engine():
    """Create schema once per test session against PostgreSQL."""
    engine = create_db_engine(get_test_database_url())
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session(test_engine) -> Generator[Session, None, None]:
    """Provide a clean PostgreSQL session with truncated placements table per test."""
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    with test_engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE placements RESTART IDENTITY"))

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def make_client(db_session: Session):
    """Factory fixture producing a FastAPI TestClient with customizable test settings."""

    def _make_client(
        roster_sizes_json: str = '{"2023-27": 100, "2022-26": 100}',
        admin_key: str = "test-admin-key",
        token_secret: str = "test-token-secret-at-least-32-chars",
        token_ttl_minutes: int = 60,
    ) -> TestClient:
        reset_login_throttle()
        test_settings = Settings(
            env="test",
            database_url=get_test_database_url(),
            cors_origins="http://localhost:5173",
            roster_sizes_json=roster_sizes_json,
            admin_key=admin_key,
            token_secret=token_secret,
            token_ttl_minutes=token_ttl_minutes,
        )

        def _override_db():
            yield db_session

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_settings] = lambda: test_settings
        return TestClient(app)

    yield _make_client
    app.dependency_overrides.clear()
