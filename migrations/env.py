from backend.app.models.user import User
from logging.config import fileConfig

from alembic import context

from backend.app.database import engine
from backend.app.models import (  # noqa: F401
    ActivityEvent,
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
    ResearchProject,
    ResearchSource,
    StudioWorkspace,
    Task,
    User,
    UserSettings,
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
