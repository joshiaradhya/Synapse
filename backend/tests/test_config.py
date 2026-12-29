import pytest
from pydantic import ValidationError

from backend.app.config import Settings
from backend.app.database import engine

BASE = {
    "postgres_user": "synapse",
    "postgres_password": "local-development-password",
    "postgres_db": "synapse_db",
    "jwt_secret_key": "development-test-key",
}


def make_settings(**overrides):
    return Settings(_env_file=None, **(BASE | overrides))


def test_valid_development_configuration():
    settings = make_settings(environment="development", debug=True)
    assert settings.environment == "development"
    assert settings.debug is True


def test_application_account_store_uses_postgresql_not_ephemeral_sqlite():
    assert engine.url.get_backend_name() == "postgresql"
    assert engine.url.database


def test_valid_production_configuration():
    settings = make_settings(
        environment="production",
        postgres_password="p" * 20,
        jwt_secret_key="j" * 48,
        frontend_origin="https://synapse.example",
        cookie_secure=True,
    )
    assert settings.environment == "production"
    assert settings.cookie_secure is True


@pytest.mark.parametrize("secret", ["short", "x" * 31])
def test_production_rejects_missing_or_weak_jwt_secret(secret):
    with pytest.raises(ValidationError):
        make_settings(environment="production", postgres_password="p" * 20, jwt_secret_key=secret)


def test_production_rejects_weak_database_password():
    with pytest.raises(ValidationError):
        make_settings(environment="production", postgres_password="too-short", jwt_secret_key="j" * 48)


def test_production_rejects_debug_and_insecure_cookie():
    for overrides in ({"debug": True}, {"cookie_secure": False}):
        with pytest.raises(ValidationError):
            make_settings(environment="production", postgres_password="p" * 20, jwt_secret_key="j" * 48, **overrides)


def test_production_requires_https_frontend_origin():
    with pytest.raises(ValidationError):
        make_settings(environment="production", postgres_password="p" * 20, jwt_secret_key="j" * 48, frontend_origin="http://synapse.example")


def test_invalid_port_is_rejected():
    with pytest.raises(ValidationError):
        make_settings(postgres_port=70000)


def test_plan_quota_configuration_defaults_and_operator_ids_are_validated():
    configured = make_settings(subscription_admin_user_ids="12,34")
    assert configured.personal_requests_per_minute == 5
    assert configured.personal_daily_request_limit == 100
    assert configured.personal_monthly_request_limit == 2000
    assert configured.personal_concurrent_request_limit == 2
    assert configured.student_requests_per_minute == 10
    assert configured.student_daily_request_limit == 250
    assert configured.student_monthly_request_limit == 5000
    assert configured.student_concurrent_request_limit == 3
    assert configured.subscription_admin_ids == frozenset({12, 34})
    for overrides in (
        {"personal_requests_per_minute": 0},
        {"student_daily_request_limit": -1},
        {"subscription_admin_user_ids": "not-an-id"},
        {"subscription_admin_user_ids": "12,12"},
    ):
        with pytest.raises(ValidationError):
            make_settings(**overrides)


def test_trusted_proxy_cidrs_are_optional_and_validated():
    assert make_settings().trusted_proxy_cidrs == ""
    configured = make_settings(trusted_proxy_cidrs="127.0.0.1/32,10.20.0.0/16")
    assert configured.trusted_proxy_cidrs == "127.0.0.1/32,10.20.0.0/16"
    with pytest.raises(ValidationError):
        make_settings(trusted_proxy_cidrs="not-a-network")


def test_worker_configuration_defaults_and_bounds():
    settings = make_settings()
    assert settings.worker_concurrency == 2
    assert settings.worker_lease_seconds == 60
    assert settings.worker_heartbeat_seconds == 20
    assert settings.worker_retry_max_seconds == 300
    for overrides in (
        {"worker_concurrency": 0},
        {"worker_heartbeat_seconds": 60},
        {"worker_action_timeout_seconds": 60},
        {"worker_retry_max_seconds": 1, "worker_retry_base_seconds": 5},
    ):
        with pytest.raises(ValidationError):
            make_settings(**overrides)


def test_ollama_models_require_a_server_url_and_urls_are_safe():
    with pytest.raises(ValidationError):
        make_settings(ollama_chat_model="local-chat")
    with pytest.raises(ValidationError):
        make_settings(ollama_base_url="http://user:password@localhost:11434", ollama_chat_model="local-chat")
    with pytest.raises(ValidationError):
        make_settings(
            environment="production", postgres_password="p" * 20, jwt_secret_key="j" * 48,
            cookie_secure=True, ollama_base_url="http://model.internal:11434", ollama_chat_model="local-chat",
        )
    development = make_settings(ollama_base_url="http://127.0.0.1:11434", ollama_chat_model="local-chat")
    assert development.ollama_chat_model == "local-chat"
    pooled = make_settings(
        ollama_base_url="http://127.0.0.1:11434",
        ollama_instance_urls="https://ollama-2.example,https://ollama-3.example",
        ollama_chat_model="local-chat",
    )
    assert pooled.ollama_urls == (
        "http://127.0.0.1:11434", "https://ollama-2.example", "https://ollama-3.example",
    )
    with pytest.raises(ValidationError):
        make_settings(ollama_instance_urls="http://user:secret@ollama-2.example", ollama_chat_model="local-chat")


def test_mcp_encryption_key_and_stdio_profiles_are_validated():
    from cryptography.fernet import Fernet

    key = Fernet.generate_key().decode("ascii")
    configured = make_settings(
        mcp_credential_encryption_key=key,
        mcp_allowed_hosts="mcp.example",
        mcp_egress_proxy_url="http://proxy.example",
    )
    assert configured.mcp_allowed_host_set == {"mcp.example"}
    with pytest.raises(ValidationError):
        make_settings(mcp_credential_encryption_key="not-a-fernet-key")
    with pytest.raises(ValidationError):
        make_settings(mcp_allowed_hosts="mcp.example")
    with pytest.raises(ValidationError):
        make_settings(mcp_stdio_profiles='{"local":{"command":"/usr/bin/echo","cwd":"/tmp"}}')
    with pytest.raises(ValidationError):
        make_settings(
            mcp_stdio_sandbox_command="bwrap",
            mcp_stdio_sandbox_args='["--"]',
        )


def test_production_mcp_hosts_require_key_and_egress_proxy():
    from cryptography.fernet import Fernet

    base = {
        "environment": "production",
        "postgres_password": "p" * 20,
        "jwt_secret_key": "j" * 48,
        "cookie_secure": True,
        "mcp_allowed_hosts": "mcp.example",
        "mcp_credential_encryption_key": Fernet.generate_key().decode("ascii"),
    }
    with pytest.raises(ValidationError):
        make_settings(**base)
    configured = make_settings(**(base | {"mcp_egress_proxy_url": "https://egress.example"}))
    assert configured.mcp_egress_proxy_url == "https://egress.example"
