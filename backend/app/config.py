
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
    # CIDRs of ingress proxies that overwrite X-Forwarded-For with exactly one
    # validated client IP. Empty means network throttling is disabled.
    trusted_proxy_cidrs: str = ""
    # Optional OIDC provider audience. Google sign-in remains unavailable until configured.
    google_client_id: str | None = None
    # Optional, server-only local Ollama integration. No provider is enabled by default.
    ollama_base_url: str | None = None
    # Comma-separated additional operator-managed Ollama origins. The gateway
    # tries these in order and falls through only to another Ollama instance.
    ollama_instance_urls: str | None = None
    ollama_chat_model: str | None = None
    ollama_embedding_model: str | None = None
    # MCP connections are limited to exact operator-approved hosts. Credentials
    # are not accepted unless a stable Fernet key is provisioned on the server.
    mcp_allowed_hosts: str = ""
    mcp_credential_encryption_key: str | None = None
    mcp_egress_proxy_url: str | None = None
    mcp_stdio_sandbox_command: str | None = None
    mcp_stdio_sandbox_args: str = ""
    mcp_stdio_profiles: str = ""

    # AI plan policy is centrally configured. Changing these values changes
    # enforcement for all accounts on the corresponding effective plan.
    personal_requests_per_minute: int = 5
    personal_daily_request_limit: int = 100
    personal_monthly_request_limit: int = 2000
    personal_concurrent_request_limit: int = 2
    student_requests_per_minute: int = 10
    student_daily_request_limit: int = 250
    student_monthly_request_limit: int = 5000
    student_concurrent_request_limit: int = 3
    # Comma-separated backend user IDs authorized to operate Student
    # entitlements. Empty means no operator API access.
    subscription_admin_user_ids: str = ""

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
        if any(value <= 0 for value in (
            self.personal_requests_per_minute,
            self.personal_daily_request_limit,
            self.personal_monthly_request_limit,
            self.personal_concurrent_request_limit,
            self.student_requests_per_minute,
            self.student_daily_request_limit,
            self.student_monthly_request_limit,
            self.student_concurrent_request_limit,
        )):
            raise ValueError("AI plan request limits must be positive")
        if self.subscription_admin_user_ids:
            try:
                operator_ids = [int(value.strip()) for value in self.subscription_admin_user_ids.split(",") if value.strip()]
            except ValueError:
                raise ValueError("SUBSCRIPTION_ADMIN_USER_IDS must contain comma-separated positive user IDs") from None
            if any(value <= 0 for value in operator_ids) or len(operator_ids) != len(set(operator_ids)):
                raise ValueError("SUBSCRIPTION_ADMIN_USER_IDS must contain unique positive user IDs")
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
        if self.trusted_proxy_cidrs:
            import ipaddress
            try:
                tuple(
                    ipaddress.ip_network(value.strip(), strict=False)
                    for value in self.trusted_proxy_cidrs.split(",")
                    if value.strip()
                )
            except ValueError:
                raise ValueError("TRUSTED_PROXY_CIDRS must be a comma-separated list of IP networks") from None
        if self.environment == "production":
            if len(self.jwt_secret_key.encode("utf-8")) < 32:
                raise ValueError("JWT_SECRET_KEY must be at least 32 bytes in production")
            if len(self.postgres_password) < 16:
                raise ValueError("POSTGRES_PASSWORD must be at least 16 characters in production")
            if self.debug:
                raise ValueError("DEBUG must be false in production")
            if self.cookie_secure is False:
                raise ValueError("COOKIE_SECURE cannot be false in production")
        configured_ollama_urls = self.ollama_urls
        if any((self.ollama_chat_model, self.ollama_embedding_model)) and not configured_ollama_urls:
            raise ValueError("OLLAMA_BASE_URL or OLLAMA_INSTANCE_URLS is required when an Ollama model is configured")
        for ollama_url in configured_ollama_urls:
            from urllib.parse import urlsplit
            parsed_ollama = urlsplit(ollama_url)
            if (
                parsed_ollama.scheme not in {"http", "https"}
                or not parsed_ollama.hostname
                or parsed_ollama.username is not None
                or parsed_ollama.password is not None
                or parsed_ollama.query
                or parsed_ollama.fragment
            ):
                raise ValueError("OLLAMA_BASE_URL must be an HTTP(S) URL without credentials, query, or fragment")
            if self.environment == "production" and parsed_ollama.scheme != "https":
                raise ValueError("Configured Ollama origins must use HTTPS in production")
        if self.mcp_credential_encryption_key:
            from cryptography.fernet import Fernet
            try:
                Fernet(self.mcp_credential_encryption_key.encode("ascii"))
            except (ValueError, TypeError, UnicodeEncodeError):
                raise ValueError("MCP_CREDENTIAL_ENCRYPTION_KEY must be a valid Fernet key") from None
        if self.mcp_egress_proxy_url:
            from urllib.parse import urlsplit
            proxy = urlsplit(self.mcp_egress_proxy_url)
            if (
                proxy.scheme not in {"http", "https"}
                or not proxy.hostname
                or proxy.query
                or proxy.fragment
                or proxy.path not in {"", "/"}
            ):
                raise ValueError("MCP_EGRESS_PROXY_URL must be an HTTP(S) proxy origin")
            if self.environment == "production" and proxy.scheme != "https":
                raise ValueError("MCP_EGRESS_PROXY_URL must use HTTPS in production")
        if self.mcp_stdio_sandbox_command is not None:
            from pathlib import Path
            sandbox_command = Path(self.mcp_stdio_sandbox_command)
            if not sandbox_command.is_absolute():
                raise ValueError("MCP_STDIO_SANDBOX_COMMAND must be an absolute executable path")
        import json
        try:
            sandbox_args = json.loads(self.mcp_stdio_sandbox_args or "[]")
            stdio_profiles = json.loads(self.mcp_stdio_profiles or "{}")
        except (TypeError, ValueError):
            raise ValueError("MCP STDIO sandbox settings must be valid JSON") from None
        if (
            not isinstance(sandbox_args, list)
            or any(not isinstance(arg, str) or "\x00" in arg for arg in sandbox_args)
            or not isinstance(stdio_profiles, dict)
        ):
            raise ValueError("MCP STDIO sandbox settings have an invalid shape")
        if stdio_profiles and not self.mcp_stdio_sandbox_command:
            raise ValueError("MCP_STDIO_SANDBOX_COMMAND is required when an STDIO profile exists")
        if self.mcp_stdio_sandbox_command and (not sandbox_args or sandbox_args[-1] != "--"):
            raise ValueError("MCP_STDIO_SANDBOX_ARGS must end in the sandbox command separator --")
        for profile_name, profile in stdio_profiles.items():
            if (
                not isinstance(profile_name, str)
                or not profile_name.isascii()
                or not isinstance(profile, dict)
                or not isinstance(profile.get("command"), str)
                or not Path(profile["command"]).is_absolute()
                or not isinstance(profile.get("cwd"), str)
                or not Path(profile["cwd"]).is_absolute()
                or not isinstance(profile.get("args", []), list)
                or any(not isinstance(arg, str) or "\x00" in arg for arg in profile.get("args", []))
            ):
                raise ValueError("MCP STDIO profile configuration is invalid")
        if self.environment == "production" and self.mcp_allowed_host_set and not self.mcp_credential_encryption_key:
            raise ValueError("MCP_CREDENTIAL_ENCRYPTION_KEY is required when MCP hosts are enabled in production")
        if self.mcp_allowed_host_set and not self.mcp_egress_proxy_url:
            raise ValueError("MCP_EGRESS_PROXY_URL is required when MCP hosts are enabled")
        return self

    @property
    def mcp_allowed_host_set(self) -> set[str]:
        return {host.strip().lower().rstrip(".") for host in self.mcp_allowed_hosts.split(",") if host.strip()}

    @property
    def subscription_admin_ids(self) -> frozenset[int]:
        return frozenset(int(value.strip()) for value in self.subscription_admin_user_ids.split(",") if value.strip())

    @property
    def ollama_urls(self) -> tuple[str, ...]:
        values = ([self.ollama_base_url] if self.ollama_base_url else [])
        if self.ollama_instance_urls:
            values.extend(item.strip() for item in self.ollama_instance_urls.split(",") if item.strip())
        # Preserve operator order while ignoring duplicate origins.
        return tuple(dict.fromkeys(value.rstrip("/") for value in values))


# Create one shared settings instance
settings = Settings()
