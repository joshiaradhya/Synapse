import os
import re

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from backend.app.models import Base


@pytest.fixture
def pg_session_factory():
    database_url = os.environ.get("SYNAPSE_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("SYNAPSE_TEST_DATABASE_URL is required for PostgreSQL integration tests")
    url = make_url(database_url)
    db_name = (url.database or "").lower()
    host = (url.host or "").lower()
    disposable_name = re.search(r"(^|[_-])(test|ci|verify|integration)([_-]|$)", db_name)
    production_name = re.search(r"(^|[_-])(prod|production|live|main)([_-]|$)", db_name)
    if (
        url.get_backend_name() != "postgresql"
        or not disposable_name
        or production_name
        or host not in {"localhost", "127.0.0.1", "::1", "postgres", "db"}
    ):
        raise pytest.UsageError("SYNAPSE_TEST_DATABASE_URL must target a disposable PostgreSQL test database")
    if os.environ.get("ENVIRONMENT", "test").lower() == "production":
        raise pytest.UsageError("PostgreSQL integration tests cannot run with ENVIRONMENT=production")

    engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) PRIMARY KEY NOT NULL)"
        ))
        connection.execute(text("DELETE FROM alembic_version"))
        connection.execute(
            text("INSERT INTO alembic_version (version_num) VALUES ('b6a4e2d9c710')")
        )
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        yield factory
    finally:
        Base.metadata.drop_all(engine)
        with engine.begin() as connection:
            connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
        engine.dispose()


@pytest.fixture
def pg_db(pg_session_factory):
    db = pg_session_factory()
    try:
        yield db
    finally:
        db.close()
