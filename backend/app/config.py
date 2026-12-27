
from pathlib import Path
import os

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# Locate the project's root .env file
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):

    environment: str = "development"
    debug: bool = False

    # PostgreSQL configuration
    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # JWT configuration
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    cookie_secure: bool | None = None
    frontend_origin: str | None = None

    # The worker is a separate, opt-in process using this bounded policy.
    worker_concurrency: int = 2
    worker_poll_seconds: float = 1.0
    worker_poll_max_seconds: float = 5.0
    worker_lease_seconds: int = 60
    worker_heartbeat_seconds: int = 20
    worker_readiness_stale_seconds: int = 60
    worker_action_timeout_seconds: int = 30
    worker_retry_base_seconds: int = 5
    worker_retry_max_seconds: int = 300
    worker_shutdown_grace_seconds: int = 30

    # Pydantic Settings configuration
    model_config = SettingsConfigDict(
        env_file=ENV_FILE if os.environ.get("ENVIRONMENT", "development").lower() != "production" else None,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
    )

    @model_validator(mode="after")
    def validate_runtime_configuration(self):
        if self.environment not in {"development", "test", "production"}:
            raise ValueError("ENVIRONMENT must be development, test, or production")
        if not 1 <= self.postgres_port <= 65535:
            raise ValueError("POSTGRES_PORT must be between 1 and 65535")
        if self.access_token_expire_minutes <= 0:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be positive")
        if self.jwt_algorithm != "HS256":
            raise ValueError("JWT_ALGORITHM must be HS256")
        if not 1 <= self.worker_concurrency <= 10:
            raise ValueError("WORKER_CONCURRENCY must be between 1 and 10")
        if not 0.1 <= self.worker_poll_seconds <= self.worker_poll_max_seconds <= 60:
            raise ValueError("Worker poll intervals must be ordered and between 0.1 and 60 seconds")
        if not 10 <= self.worker_lease_seconds <= 600:
            raise ValueError("WORKER_LEASE_SECONDS must be between 10 and 600")
        if not 1 <= self.worker_heartbeat_seconds < self.worker_lease_seconds:
            raise ValueError("WORKER_HEARTBEAT_SECONDS must be positive and shorter than the lease")
        if not self.worker_heartbeat_seconds < self.worker_readiness_stale_seconds <= 1800:
            raise ValueError("WORKER_READINESS_STALE_SECONDS must exceed heartbeat and be at most 1800")
        if not 1 <= self.worker_action_timeout_seconds < self.worker_lease_seconds:
            raise ValueError("WORKER_ACTION_TIMEOUT_SECONDS must be positive and shorter than the lease")
        if not 1 <= self.worker_retry_base_seconds <= self.worker_retry_max_seconds <= 3600:
            raise ValueError("Worker retry delays must be ordered and no greater than one hour")
        if not 1 <= self.worker_shutdown_grace_seconds <= 600:
            raise ValueError("WORKER_SHUTDOWN_GRACE_SECONDS must be between 1 and 600")
        if self.frontend_origin is not None:
            from urllib.parse import urlsplit
            parsed = urlsplit(self.frontend_origin)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.path not in {"", "/"}:
                raise ValueError("FRONTEND_ORIGIN must be an HTTP(S) origin without a path")
            if self.environment == "production" and parsed.scheme != "https":
                raise ValueError("FRONTEND_ORIGIN must use HTTPS in production")
        if self.environment == "production":
            if len(self.jwt_secret_key.encode("utf-8")) < 32:
                raise ValueError("JWT_SECRET_KEY must be at least 32 bytes in production")
            if len(self.postgres_password) < 16:
                raise ValueError("POSTGRES_PASSWORD must be at least 16 characters in production")
            if self.debug:
                raise ValueError("DEBUG must be false in production")
            if self.cookie_secure is False:
                raise ValueError("COOKIE_SECURE cannot be false in production")
        return self


# Create one shared settings instance
settings = Settings()
