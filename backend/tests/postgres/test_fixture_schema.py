"""Regression checks for fixture-level schema isolation on real PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import text

from backend.app.models import Base
from backend.tests.postgres.conftest import isolated_postgres_session_factory

pytestmark = pytest.mark.postgres


def test_fixture_schema_has_one_version_table_and_application_tables(pg_session_factory):
    assert "alembic_version" not in Base.metadata.tables
    with pg_session_factory() as db:
        schema_name = db.scalar(text("SELECT current_schema()"))
        version_table_count = db.scalar(text(
            "SELECT count(*) FROM information_schema.tables "
            "WHERE table_schema = current_schema() AND table_name = 'alembic_version'"
        ))
        users_exists = db.scalar(text(
            "SELECT to_regclass(format('%I.users', current_schema())) IS NOT NULL"
        ))
        assert schema_name.startswith("synapse_test_")
        assert version_table_count == 1
        assert users_exists is True


def test_independent_and_concurrent_fixture_sessions_keep_their_schema(
    pg_session_factory, pg_test_target
):
    first = pg_session_factory()
    second = pg_session_factory()
    try:
        assert first.scalar(text("SELECT pg_backend_pid()")) != second.scalar(text("SELECT pg_backend_pid()"))
        first_schema = first.execute(text(
            "SELECT current_schema(), current_database(), current_schemas(true), current_setting('search_path')"
        )).one()
        second_schema = second.execute(text(
            "SELECT current_schema(), current_database(), current_schemas(true), current_setting('search_path')"
        )).one()
        assert first_schema[0].startswith("synapse_test_")
        assert first_schema[1] == pg_test_target.database_name
        assert first_schema[0] in first_schema[2]
        assert first_schema[3].split(",", 1)[0].strip(' "') == first_schema[0]
        assert second_schema[0] == first_schema[0]
        assert second_schema[1] == pg_test_target.database_name
        assert second_schema[0] in second_schema[2]
        assert second_schema[3].split(",", 1)[0].strip(' "') == second_schema[0]
    finally:
        first.close()
        second.close()

    barrier = Barrier(2)

    def inspect_schema(_index):
        with pg_session_factory() as db:
            barrier.wait(timeout=5)
            return db.execute(text(
                "SELECT current_database(), current_schema(), current_schemas(true), "
                "current_setting('search_path'), to_regclass('users') IS NOT NULL"
            )).one()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(inspect_schema, range(2)))
    assert results[0][1].startswith("synapse_test_")
    assert results[0][1] == results[1][1]
    assert results[0][0] == results[1][0] == pg_test_target.database_name
    assert all(result[1] in result[2] for result in results)
    assert all(result[3].split(",", 1)[0].strip(' "') == result[1] for result in results)
    assert all(result[4] is True for result in results)


def test_application_table_is_not_visible_outside_fixture_schema(pg_session_factory):
    with pg_session_factory() as db:
        schema_name = db.scalar(text("SELECT current_schema()"))
        assert db.scalar(text("SELECT to_regclass('users') IS NOT NULL")) is True
        assert schema_name != "public"

        sibling_schema = f"synapse_test_{uuid4().hex}"
        marker_table = f"marker_{uuid4().hex}"
        db.execute(text(f'CREATE SCHEMA "{sibling_schema}"'))
        try:
            db.execute(text(f'CREATE TABLE "{sibling_schema}"."{marker_table}" (id integer)'))
            db.commit()
            assert db.scalar(text(f"SELECT to_regclass('{marker_table}') IS NULL")) is True
            assert db.scalar(text(
                f"SELECT to_regclass(format('%I.%I', '{sibling_schema}', '{marker_table}')) IS NOT NULL"
            )) is True
        finally:
            db.rollback()
            # This test created the sibling schema and owns its cleanup.
            db.execute(text(f'DROP SCHEMA "{sibling_schema}" CASCADE'))
            db.commit()


def test_two_fixture_invocations_have_distinct_schemas_and_no_cross_visibility(pg_test_target):
    with isolated_postgres_session_factory(pg_test_target) as first_factory:
        with isolated_postgres_session_factory(pg_test_target) as second_factory:
            with first_factory() as first, second_factory() as second:
                first_schema = first.scalar(text("SELECT current_schema()"))
                second_schema = second.scalar(text("SELECT current_schema()"))
                assert first_schema != second_schema
                first.execute(text('CREATE TABLE fixture_isolation_marker (id integer)'))
                first.commit()
                assert first.scalar(text("SELECT to_regclass('fixture_isolation_marker') IS NOT NULL")) is True
                assert second.scalar(text("SELECT to_regclass('fixture_isolation_marker') IS NULL")) is True


def test_failed_fixture_initialization_drops_only_its_generated_schema(pg_test_target, monkeypatch):
    from backend.tests.postgres import conftest as fixture_module
    from sqlalchemy import create_engine

    schema_name = fixture_module._new_schema_name()

    def fail_metadata_initialization(_engine):
        raise RuntimeError("controlled metadata initialization failure")

    monkeypatch.setattr(Base.metadata, "create_all", fail_metadata_initialization)
    with pytest.raises(RuntimeError, match="controlled metadata initialization failure"):
        with isolated_postgres_session_factory(pg_test_target, schema_name=schema_name):
            pytest.fail("The factory should fail before yielding")

    engine = create_engine(pg_test_target.url, connect_args={"connect_timeout": 5})
    try:
        with engine.connect() as connection:
            remaining = connection.scalar(text(
                "SELECT count(*) FROM information_schema.schemata WHERE schema_name = :name"
            ), {"name": schema_name})
        assert remaining == 0
    finally:
        engine.dispose()
