"""Fail-closed validation for destructive PostgreSQL integration fixtures."""

from dataclasses import dataclass
import re

from sqlalchemy.exc import ArgumentError
from sqlalchemy.engine import URL, make_url

DISPOSABLE_CONFIRMATION = "I_CONFIRM_THIS_IS_AN_EMPTY_DISPOSABLE_TEST_DATABASE"
_DISPOSABLE_NAME = re.compile(r"(^|[_-])(test|tests|ci|verify|integration)([_-]|$)")
_PRODUCTION_NAME = re.compile(r"(^|[_-])(prod|production|live|main)([_-]|$)")
_SAFE_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")
_BLOCKED_NAMES = {
    "synapse_db",
    "synapse_m2e_acceptance",
    "synapse_m5_m6_test",
    "synapse_m5_m6_migration_verify",
}
_ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1", "db", "postgres"}
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True)
class PostgresTestTarget:
    url: URL
    database_name: str


def validate_postgres_test_target(
    database_url: str | None,
    expected_database: str | None,
    disposable_confirmation: str | None,
    *,
    application_database: str | None,
    environment: str | None,
) -> PostgresTestTarget:
    """Validate explicit disposable intent before a fixture can create/drop schema."""
    if not database_url:
        raise ValueError("SYNAPSE_TEST_DATABASE_URL is required for PostgreSQL integration tests")
    if disposable_confirmation != DISPOSABLE_CONFIRMATION:
        raise ValueError("Explicit disposable PostgreSQL test database confirmation is required")
    if environment and environment.lower() == "production":
        raise ValueError("PostgreSQL integration tests cannot run with ENVIRONMENT=production")
    if not expected_database or not _SAFE_NAME.fullmatch(expected_database):
        raise ValueError("SYNAPSE_TEST_DATABASE_NAME must be an explicit safe database name")
    if not _DISPOSABLE_NAME.search(expected_database):
        raise ValueError("The PostgreSQL test database name must identify a test, CI, verify, or integration database")
    if _PRODUCTION_NAME.search(expected_database):
        raise ValueError("Production-named databases cannot be used for PostgreSQL integration tests")

    try:
        url = make_url(database_url)
    except (ArgumentError, TypeError, ValueError):
        raise ValueError("SYNAPSE_TEST_DATABASE_URL is invalid") from None
    database_name = (url.database or "").lower()
    host = (url.host or "").lower()
    if url.get_backend_name() != "postgresql":
        raise ValueError("SYNAPSE_TEST_DATABASE_URL must use PostgreSQL")
    if host not in _ALLOWED_HOSTS:
        raise ValueError("PostgreSQL integration tests are limited to the local or CI database service")
    allowed_host_ports = (None, 5432, 5433) if host in _LOOPBACK_HOSTS else (None, 5432)
    if url.port not in allowed_host_ports:
        raise ValueError("PostgreSQL integration tests allow only loopback host ports 5432 or 5433")
    if database_name != expected_database.lower():
        raise ValueError("The URL database must exactly match SYNAPSE_TEST_DATABASE_NAME")
    if database_name in _BLOCKED_NAMES or database_name == (application_database or "").lower():
        raise ValueError("The configured application database cannot be used for PostgreSQL integration tests")
    return PostgresTestTarget(url=url, database_name=database_name)


def validate_live_postgres_identity(
    actual_database: str | None,
    server_version: str,
    server_port: int | None,
    expected_database: str,
) -> None:
    """Validate server identity independently from the host-published TCP port."""
    if actual_database != expected_database:
        raise ValueError("Connected PostgreSQL database did not match the confirmed test database")
    version_parts = server_version.split()
    if not version_parts or not version_parts[0].startswith("17."):
        raise ValueError("PostgreSQL integration tests require PostgreSQL 17")
    if server_port != 5432:
        raise ValueError("PostgreSQL server must report its internal port as 5432")
