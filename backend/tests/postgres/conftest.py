import os
import re
from contextlib import contextmanager
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.app.config import settings
from backend.app.models import Base
from backend.tests.postgres.safety import (
    validate_live_postgres_identity,
    validate_postgres_test_target,
)

DISPOSABLE_CONFIRMATION_ENV = "SYNAPSE_TEST_DATABASE_DISPOSABLE"


def _new_schema_name() -> str:
    return f"synapse_test_{uuid4().hex}"


def _test_engine_for_schema(target, schema_name: str):
    # libpq applies options during connection startup, outside a transaction.
    # A plain SET in a DBAPI connect event is transactional under psycopg 3 and
    # SQLAlchemy's rollback-on-return can silently reset it to public.
    if not re.fullmatch(r"synapse_test_[0-9a-f]{32}", schema_name):
        raise ValueError("Generated PostgreSQL test schema name is invalid")
    return create_engine(
        target.url,
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": 5,
            "options": f"-csearch_path={schema_name}",
        },
    )


@pytest.fixture
def pg_test_target():
    database_url = os.environ.get("SYNAPSE_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("SYNAPSE_TEST_DATABASE_URL is required for PostgreSQL integration tests")
    try:
        target = validate_postgres_test_target(
            database_url,
            os.environ.get("SYNAPSE_TEST_DATABASE_NAME"),
            os.environ.get(DISPOSABLE_CONFIRMATION_ENV),
            application_database=settings.postgres_db,
            environment=settings.environment,
        )
    except ValueError as error:
        raise pytest.UsageError(str(error)) from None

    return target


@contextmanager
def isolated_postgres_session_factory(target, *, schema_name: str | None = None):
    bootstrap_engine = create_engine(target.url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
    try:
        with bootstrap_engine.connect() as connection:
            actual_database = connection.scalar(text("SELECT current_database()"))
            server_version = connection.scalar(text("SHOW server_version"))
            server_port = connection.scalar(text("SELECT inet_server_port()"))
            validate_live_postgres_identity(
                actual_database, server_version, server_port, target.database_name
            )
    except ValueError as error:
        bootstrap_engine.dispose()
        raise pytest.UsageError(str(error)) from None
    except Exception:
        bootstrap_engine.dispose()
        raise

    # Every fixture invocation receives an independent schema. Even parallel
    # pytest workers cannot see or clean another fixture's tables/version row.
    schema_name = schema_name or _new_schema_name()
    if not re.fullmatch(r"synapse_test_[0-9a-f]{32}", schema_name):
        bootstrap_engine.dispose()
        raise ValueError("Generated PostgreSQL test schema name is invalid")
    schema_created = False
    engine = None
    try:
        with bootstrap_engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema_name}"'))
        schema_created = True

        engine = _test_engine_for_schema(target, schema_name)
        with engine.connect() as connection:
            identity = connection.execute(text(
                "SELECT current_database(), current_schema(), current_schemas(true), "
                "current_setting('search_path'), inet_server_port()"
            )).one()
            actual_database, actual_schema, actual_schemas, search_path, server_port = identity
            if actual_database != target.database_name or actual_schema != schema_name:
                raise pytest.UsageError("PostgreSQL test connection escaped its isolated schema")
            if schema_name not in actual_schemas or search_path.split(",", 1)[0].strip(' "') != schema_name:
                raise pytest.UsageError("PostgreSQL test search_path is not pinned to its isolated schema")
            if server_port != 5432:
                raise pytest.UsageError("PostgreSQL server must report its internal port as 5432")
        Base.metadata.create_all(engine)
        with engine.begin() as connection:
            if "alembic_version" in Base.metadata.tables:
                raise pytest.UsageError("alembic_version must not be registered in application metadata")
            connection.execute(text(
                "CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY NOT NULL)"
            ))
            connection.execute(
                text("INSERT INTO alembic_version (version_num) VALUES ('e4b2c9a71d53')")
            )
        factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        yield factory
    finally:
        try:
            if engine is not None:
                engine.dispose()
        finally:
            try:
                if schema_created:
                    with bootstrap_engine.begin() as connection:
                        connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
            finally:
                bootstrap_engine.dispose()


@pytest.fixture
def pg_session_factory(pg_test_target):
    with isolated_postgres_session_factory(pg_test_target) as factory:
        yield factory


@pytest.fixture
def pg_db(pg_session_factory):
    db = pg_session_factory()
    try:
        yield db
    finally:
        db.close()
