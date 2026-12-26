import pytest
from pydantic import ValidationError

from backend.app.config import Settings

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
