import pytest

from backend.tests.postgres.conftest import _new_schema_name
from backend.tests.postgres.safety import (
    DISPOSABLE_CONFIRMATION,
    validate_live_postgres_identity,
    validate_postgres_test_target,
)


def _valid_target(**overrides):
    values = {
        "database_url": "postgresql+psycopg://tester:placeholder@localhost:5432/synapse_m5_test",
        "expected_database": "synapse_m5_test",
        "disposable_confirmation": DISPOSABLE_CONFIRMATION,
        "application_database": "synapse_dev",
        "environment": "test",
    }
    values.update(overrides)
    return validate_postgres_test_target(**values)


def test_postgres_test_target_requires_explicit_url_and_disposable_confirmation():
    with pytest.raises(ValueError, match="URL is required"):
        _valid_target(database_url=None)
    with pytest.raises(ValueError, match="confirmation is required"):
        _valid_target(disposable_confirmation=None)


@pytest.mark.parametrize(
    "database_name",
    [
        "synapse", "synapse_prod", "synapse_live", "synapse_m2e_acceptance",
        "synapse_m5_m6_test", "synapse_m5_m6_migration_verify",
    ],
)
def test_postgres_test_target_rejects_non_disposable_or_protected_names(database_name):
    with pytest.raises(ValueError):
        _valid_target(
            database_url=f"postgresql://tester:placeholder@localhost:5432/{database_name}",
            expected_database=database_name,
        )


def test_postgres_test_target_rejects_application_database_even_with_test_like_name():
    with pytest.raises(ValueError, match="application database"):
        _valid_target(application_database="synapse_m5_test")


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"expected_database": "another_test"}, "exactly match"),
        ({"environment": "production"}, "ENVIRONMENT=production"),
        ({"database_url": "sqlite:///synapse_m5_test"}, "must use PostgreSQL"),
        ({"database_url": "postgresql://tester@remote.example/synapse_m5_test"}, "local or CI"),
        ({"database_url": "postgresql://tester@localhost:5431/synapse_m5_test"}, "ports 5432 or 5433"),
        ({"database_url": "postgresql://tester@localhost:5434/synapse_m5_test"}, "ports 5432 or 5433"),
        ({"database_url": "postgresql://tester@db:5433/synapse_m5_test"}, "ports 5432 or 5433"),
    ],
)
def test_postgres_test_target_rejects_unsafe_configuration(overrides, message):
    with pytest.raises(ValueError, match=message):
        _valid_target(**overrides)


def test_postgres_test_target_accepts_exact_confirmed_local_disposable_database():
    target = _valid_target()

    assert target.database_name == "synapse_m5_test"
    assert target.url.host == "localhost"
    assert target.url.database == target.database_name


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1"])
def test_postgres_test_target_accepts_docker_published_loopback_port_5433(host):
    target = _valid_target(
        database_url=f"postgresql+psycopg://tester:placeholder@{host}:5433/synapse_m5_test"
    )

    assert target.url.host == host
    assert target.url.port == 5433


@pytest.mark.parametrize(
    "database, version, port, valid",
    [
        ("synapse_m5_test", "17.12", 5432, True),
        ("synapse_m5_test", "17.12", 5433, False),
        ("synapse_other_test", "17.12", 5432, False),
        ("synapse_m5_test", "16.9", 5432, False),
    ],
)
def test_live_postgres_identity_still_requires_expected_db_pg17_internal_5432(
    database, version, port, valid
):
    if valid:
        validate_live_postgres_identity(database, version, port, "synapse_m5_test")
    else:
        with pytest.raises(ValueError):
            validate_live_postgres_identity(database, version, port, "synapse_m5_test")


def test_each_postgres_fixture_schema_name_is_unique_and_isolated_prefix():
    first = _new_schema_name()
    second = _new_schema_name()

    assert first != second
    assert first.startswith("synapse_test_")
    assert second.startswith("synapse_test_")
