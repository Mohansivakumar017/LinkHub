from functools import lru_cache
from typing import Literal
from urllib.parse import unquote, urlsplit

from email_validator import EmailNotValidError, validate_email
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = "LinkHub"
    environment: Literal["local", "development", "staging", "production"] = "local"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    public_base_url: str = "http://localhost:8080"

    postgres_dsn: str = Field(
        default="postgresql+asyncpg://linkhub:linkhub@db:5432/linkhub",
        repr=False,
    )
    postgres_db: str | None = None
    postgres_user: str | None = None
    postgres_password: str | None = Field(default=None, repr=False)
    redis_dsn: str = Field(default="redis://redis:6379/0", repr=False)
    redis_password: str | None = Field(default=None, repr=False)
    redis_cache_enabled: bool = True
    redis_cache_ttl_seconds: int = Field(default=300, ge=1)
    celery_enabled: bool = False
    celery_email_enabled: bool = False
    celery_result_backend_enabled: bool = False
    rate_limit_enabled: bool = False
    rate_limit_capacity: int = Field(default=20, ge=1)
    rate_limit_refill_per_second: float = Field(default=1.0, gt=0)
    rate_limit_paths: str = (
        "/api/v1/auth/login,/api/v1/auth/refresh,/api/v1/auth/register,"
        "/api/v1/auth/forgot-password,/api/v1/auth/resend-verification,"
        "/api/v1/auth/reset-password,/api/v1/auth/verify-email,"
        "/api/v1/urls/resolve/,/api/v1/urls/r/"
    )
    cleanup_click_retention_days: int = Field(default=90, ge=1)
    cleanup_schedule_cron: str = "0 2 * * *"
    expiration_notification_days: int = Field(default=3, ge=1, le=30)
    weekly_report_schedule_cron: str = "0 8 * * 1"
    platform_admin_emails: str = ""
    readiness_timeout_seconds: float = Field(default=2.0, gt=0)
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: str | None = Field(default=None, repr=False)
    smtp_from_email: str = "no-reply@localhost"
    smtp_use_tls: bool = True
    alert_email_to: str | None = None
    media_dir: str = "/app/media"
    media_base_url: str = "/media"
    geoip_database_path: str | None = None

    jwt_secret_key: str = Field(
        default="dev-only-change-this-jwt-secret-key-32chars-min",
        min_length=32,
        repr=False,
    )
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_exp_minutes: int = Field(default=15, ge=1)
    refresh_token_exp_days: int = Field(default=30, ge=1)
    verify_email_token_exp_minutes: int = Field(default=60 * 24, ge=1)
    reset_password_token_exp_minutes: int = Field(default=30, ge=1)

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    def allowed_hosts(self) -> list[str]:
        """Return production hostnames accepted by the HTTP host middleware."""
        hosts = {"localhost", "127.0.0.1"}
        public_host = urlsplit(self.public_base_url).hostname
        if public_host:
            hosts.add(public_host.lower())
        for origin in self.cors_origins:
            origin_host = urlsplit(origin).hostname
            if origin_host:
                hosts.add(origin_host.lower())
        return sorted(hosts)

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.environment != "production":
            return self
        if self.debug:
            raise ValueError("DEBUG must be false in production")
        if self.jwt_secret_key.startswith("dev-only-") or "REPLACE_WITH" in self.jwt_secret_key:
            raise ValueError("JWT_SECRET_KEY must be replaced in production")
        for field_name, value in (
            ("POSTGRES_PASSWORD", self.postgres_password),
            ("REDIS_PASSWORD", self.redis_password),
            ("SMTP_HOST", self.smtp_host),
            ("SMTP_USERNAME", self.smtp_username),
            ("SMTP_PASSWORD", self.smtp_password),
            ("SMTP_FROM_EMAIL", self.smtp_from_email),
            ("ALERT_EMAIL_TO", self.alert_email_to),
            ("PLATFORM_ADMIN_EMAILS", self.platform_admin_emails),
        ):
            if value and "REPLACE_WITH" in value:
                raise ValueError(f"{field_name} must be replaced in production")
        try:
            postgres = urlsplit(self.postgres_dsn)
            redis = urlsplit(self.redis_dsn)
            public_url = urlsplit(self.public_base_url)
        except ValueError as exc:
            raise ValueError("Production connection URLs are invalid") from exc
        if (
            postgres.scheme != "postgresql+asyncpg"
            or not postgres.hostname
            or not postgres.username
            or not postgres.password
            or not self.postgres_db
            or not self.postgres_user
            or not self.postgres_password
            or unquote(postgres.username) != self.postgres_user
            or unquote(postgres.password) != self.postgres_password
            or unquote(postgres.path.removeprefix("/")) != self.postgres_db
        ):
            raise ValueError(
                "POSTGRES_DSN credentials and database must match POSTGRES_USER, "
                "POSTGRES_PASSWORD, and POSTGRES_DB"
            )
        if (
            redis.scheme not in {"redis", "rediss"}
            or not redis.hostname
            or not redis.password
            or not self.redis_password
            or unquote(redis.password) != self.redis_password
            or redis.hostname.lower() in {"localhost", "127.0.0.1"}
        ):
            raise ValueError("REDIS_DSN must use the configured REDIS_PASSWORD")
        public_host = (public_url.hostname or "").lower()
        if (
            public_url.scheme != "https"
            or not public_host
            or public_url.username
            or public_url.password
            or public_url.path not in {"", "/"}
            or public_url.query
            or public_url.fragment
            or self._is_reserved_host(public_host)
        ):
            raise ValueError("PUBLIC_BASE_URL must be a public HTTPS origin")
        if not self.smtp_host or not self.smtp_username or not self.smtp_password:
            raise ValueError("SMTP_HOST, SMTP_USERNAME, and SMTP_PASSWORD are required in production")
        if not self.smtp_use_tls:
            raise ValueError("SMTP_USE_TLS must be enabled in production")
        if self._is_reserved_host(self.smtp_host.lower()):
            raise ValueError("SMTP_HOST must not use a reserved example or local hostname")
        try:
            public_origin = (
                public_host,
                public_url.port or 443,
            )
        except ValueError as exc:
            raise ValueError("PUBLIC_BASE_URL must use a valid HTTPS port") from exc
        cors_origins: set[tuple[str, int]] = set()
        for origin in self.cors_origins:
            parsed_origin = urlsplit(origin)
            origin_host = (parsed_origin.hostname or "").lower()
            if (
                parsed_origin.scheme != "https"
                or not origin_host
                or parsed_origin.username
                or parsed_origin.password
                or parsed_origin.path not in {"", "/"}
                or parsed_origin.query
                or parsed_origin.fragment
                or self._is_reserved_host(origin_host)
            ):
                raise ValueError("CORS_ORIGINS must contain only public HTTPS origins")
            try:
                cors_origins.add((origin_host, parsed_origin.port or 443))
            except ValueError as exc:
                raise ValueError("CORS_ORIGINS must contain valid HTTPS ports") from exc
        if public_origin not in cors_origins:
            raise ValueError("CORS_ORIGINS must include the PUBLIC_BASE_URL origin")
        if not self.platform_admin_emails.strip():
            raise ValueError("PLATFORM_ADMIN_EMAILS must configure at least one administrator")
        if not self.alert_email_to:
            raise ValueError("ALERT_EMAIL_TO is required in production")
        for email in (
            self.smtp_from_email,
            self.alert_email_to,
            *(item.strip() for item in self.platform_admin_emails.split(",")),
        ):
            self._validate_production_email(email)
        return self

    @staticmethod
    def _is_reserved_host(host: str) -> bool:
        return (
            host
            in {
                "localhost",
                "127.0.0.1",
                "example.com",
                "example.net",
                "example.org",
                "example",
                "test",
                "invalid",
            }
            or host.endswith(
                (
                    ".localhost",
                    ".local",
                    ".example.com",
                    ".example.net",
                    ".example.org",
                    ".example",
                    ".test",
                    ".invalid",
                )
            )
        )

    @classmethod
    def _validate_production_email(cls, value: str) -> None:
        if cls._is_reserved_host(value.rsplit("@", maxsplit=1)[-1].lower()):
            raise ValueError("Production email addresses must not use reserved example domains")
        try:
            validate_email(value, check_deliverability=False)
        except EmailNotValidError as exc:
            raise ValueError("Production email configuration contains an invalid address") from exc


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
