from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _production_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "production",
        "jwt_secret_key": "a" * 64,
        "postgres_dsn": "postgresql+asyncpg://app:db-secret@db:5432/linkhub",
        "postgres_db": "linkhub",
        "postgres_user": "app",
        "postgres_password": "db-secret",
        "cors_origins": ["https://links.acme.io"],
        "public_base_url": "https://links.acme.io",
        "redis_dsn": "redis://:redis-secret@redis:6379/0",
        "redis_password": "redis-secret",
        "smtp_host": "smtp.acme.io",
        "smtp_username": "mailer",
        "smtp_password": "smtp-secret",
        "smtp_from_email": "no-reply@acme.io",
        "smtp_use_tls": True,
        "alert_email_to": "alerts@acme.io",
        "platform_admin_emails": "admin@acme.io",
    }
    values.update(overrides)
    return Settings(**values)


def test_production_rejects_development_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(
            environment="production",
            jwt_secret_key="dev-only-change-this-jwt-secret-key-32chars-min",
        )


def test_production_accepts_explicit_security_configuration() -> None:
    settings = _production_settings(
        redis_dsn="rediss://:redis-secret@cache.acme.io:6380/0",
        cors_origins=["https://links.acme.io", "https://app.acme.io"],
    )

    assert settings.environment == "production"
    assert settings.allowed_hosts() == [
        "127.0.0.1",
        "app.acme.io",
        "links.acme.io",
        "localhost",
    ]


def test_settings_repr_does_not_expose_credentials_or_signing_secrets() -> None:
    settings = _production_settings()
    rendered = repr(settings)

    assert "db-secret" not in rendered
    assert "redis-secret" not in rendered
    assert "smtp-secret" not in rendered
    assert "a" * 64 not in rendered


def test_production_validation_errors_do_not_expose_secrets() -> None:
    with pytest.raises(ValidationError) as error:
        _production_settings(
            postgres_password="do-not-log-this-database-secret",
        )

    assert "do-not-log-this-database-secret" not in str(error.value)


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        _production_settings(cors_origins=["*"])


def test_production_rejects_localhost_cors() -> None:
    with pytest.raises(ValidationError, match="public HTTPS origins"):
        _production_settings(cors_origins=["http://localhost:8080"])


def test_production_rejects_database_password_mismatch() -> None:
    with pytest.raises(ValidationError, match="POSTGRES_DSN credentials"):
        _production_settings(postgres_password="different-secret")


def test_production_rejects_redis_password_mismatch() -> None:
    with pytest.raises(ValidationError, match="REDIS_DSN"):
        _production_settings(redis_password="different-secret")


def test_production_requires_configured_platform_administrator() -> None:
    with pytest.raises(ValidationError, match="PLATFORM_ADMIN_EMAILS"):
        _production_settings(platform_admin_emails="")


def test_production_rejects_reserved_example_domains() -> None:
    with pytest.raises(ValidationError, match="public HTTPS origin"):
        _production_settings(public_base_url="https://links.example.com")


def test_production_rejects_reserved_test_domains() -> None:
    with pytest.raises(ValidationError, match="public HTTPS origin"):
        _production_settings(public_base_url="https://links.acme.test")


def test_production_environment_template_is_consistent_after_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key in (
        "ENVIRONMENT",
        "DEBUG",
        "PUBLIC_BASE_URL",
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_DSN",
        "REDIS_PASSWORD",
        "REDIS_DSN",
        "JWT_SECRET_KEY",
        "SMTP_HOST",
        "SMTP_USERNAME",
        "SMTP_PASSWORD",
        "SMTP_FROM_EMAIL",
        "SMTP_USE_TLS",
        "ALERT_EMAIL_TO",
        "CORS_ORIGINS",
        "PLATFORM_ADMIN_EMAILS",
    ):
        monkeypatch.delenv(key, raising=False)

    template = (
        Path(__file__).resolve().parents[1] / ".env.production.example"
    ).read_text()
    configured = (
        template.replace(
            "REPLACE_WITH_POSTGRES_PASSWORD", "configured-postgres-secret"
        )
        .replace("REPLACE_WITH_REDIS_PASSWORD", "configured-redis-secret")
        .replace(
            "REPLACE_WITH_RANDOM_VALUE_AT_LEAST_32_CHARACTERS",
            "configured-jwt-secret-value-with-more-than-32-characters",
        )
        .replace("REPLACE_WITH_SMTP_USERNAME", "mailer")
        .replace("REPLACE_WITH_SMTP_PASSWORD", "configured-smtp-secret")
        .replace("REPLACE_WITH_GRAFANA_SECRET", "configured-grafana-secret")
        .replace("links.example.com", "links.acme.io")
        .replace("smtp.example.com", "smtp.acme.io")
        .replace("no-reply@example.com", "no-reply@acme.io")
        .replace("alerts@example.com", "alerts@acme.io")
        .replace("admin@example.com", "admin@acme.io")
    )
    env_file = tmp_path / "production.env"
    env_file.write_text(configured)

    settings = Settings(_env_file=env_file)

    assert settings.environment == "production"
    assert settings.postgres_password == "configured-postgres-secret"
    assert settings.redis_password == "configured-redis-secret"
