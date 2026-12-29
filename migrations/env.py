from backend.app.models.user import User
from logging.config import fileConfig
import os

from alembic import context
from sqlalchemy import text

from backend.app.database import engine
from backend.app.models import (  # noqa: F401
    ActivityEvent,
    AiApiKey,
    AiApiKeyEvent,
    AiRateLimitEvent,
    AiUsageEvent,
    AiUsageReservation,
    AiUserEntitlement,
    AuthSession,
    AuthSessionEvent,
    Automation,
    AutomationExecution,
    AutomationExecutionAttempt,
    AutomationWorkerInstance,
    Goal,
    IntegrationPreference,
    KnowledgeCollection,
    KnowledgeEntry,
    LearningLesson,
    LearningPath,
    Memory,
    MCPConnection,
    MCPOAuthStoreEntry,
    MCPToolGrant,
    MCPToolApproval,
    MCPToolExecution,
    Notification,
    ResearchProject,
    ResearchSource,
    StudioWorkspace,
    Task,
    User,
    UserSettings,
    UserProfile,
)
from backend.app.models.base import Base


# Alembic configuration
config = context.config


# Configure logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# SQLAlchemy metadata for autogeneration
target_metadata = Base.metadata


# Run migrations without connecting to the database
def run_migrations_offline() -> None:
    url = engine.url

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True
    )

    with context.begin_transaction():
        context.run_migrations()


# Run migrations with a database connection
def run_migrations_online() -> None:
    with engine.connect() as connection:
        if os.environ.get("SYNAPSE_M2E_ACCEPTANCE") == "1":
            database_name = connection.scalar(text("SELECT current_database()"))
            server_version = connection.scalar(text("SHOW server_version"))
            if database_name != "synapse_m2e_acceptance" or server_version.split()[0] != "17.12":
                raise RuntimeError(
                    "M2-E acceptance migrations require synapse_m2e_acceptance on PostgreSQL 17.12"
                )
            # SQLAlchemy 2 starts an implicit read transaction for the guard
            # queries. End it before Alembic configures its own migration
            # transaction, otherwise closing the connection rolls back DDL.
            connection.rollback()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True
        )

        with context.begin_transaction():
            context.run_migrations()


# Select migration mode
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
