import pytest

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.database import get_db
from backend.app.models import (  # noqa: F401
    ActivityEvent,
    Automation,
    Base,
    Goal,
    IntegrationPreference,
    KnowledgeCollection,
    KnowledgeEntry,
    LearningLesson,
    LearningPath,
    Memory,
    ResearchProject,
    ResearchSource,
    StudioWorkspace,
    Task,
    User,
    UserSettings,
)


# Create an in-memory SQLite database
TEST_DATABASE_URL = "sqlite://"

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)


@event.listens_for(test_engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
    # PostgreSQL uses its native btrim() in the normalized-email expression
    # index. Provide the equivalent deterministic function for SQLite unit tests.
    dbapi_connection.create_function(
        "btrim", 2,
        lambda value, chars: value.strip(chars) if isinstance(value, str) else value,
        deterministic=True,
    )

TestingSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False
)


# Create fresh database tables before each test
@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        # Execution retry lineage is self-referential. Disable FK enforcement
        # only while dropping this disposable in-memory test schema so a
        # parent/child test row cannot prevent teardown.
        raw = test_engine.raw_connection()
        try:
            raw.execute("PRAGMA foreign_keys=OFF")
            raw.commit()
        finally:
            raw.close()
        Base.metadata.drop_all(bind=test_engine)
        raw = test_engine.raw_connection()
        try:
            raw.execute("PRAGMA foreign_keys=ON")
            raw.commit()
        finally:
            raw.close()


# Override the application's database dependency
@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
