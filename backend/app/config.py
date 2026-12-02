import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env file from backend directory if present
basedir = Path(__file__).resolve().parent.parent
load_dotenv(basedir / ".env")


def _normalize_database_url(url: str | None) -> str | None:
    """Ensure PostgreSQL URLs use the psycopg v3 dialect while preserving SSL and other params."""
    if not url:
        return url
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _parse_trusted_origins(raw: str | None) -> list[str]:
    """Parse comma-separated explicit origin allowlist, rejecting wildcards."""
    if not raw:
        return []
    origins = []
    for item in raw.split(","):
        origin = item.strip().rstrip("/")
        if origin and origin != "*":
            origins.append(origin)
    return origins


class Config:
    """Base application configuration."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-insecure-secret-key-change-in-production")
    DEBUG = False
    TESTING = False
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = True
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max request payload ceiling

    # Session cookie hardening
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False


class DevelopmentConfig(Config):
    """Development configuration."""

    DEBUG = os.environ.get("FLASK_DEBUG", "false").lower() in ("true", "1", "yes")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:postgres@localhost:5432/tallyo_dev",
    )


class TestingConfig(Config):
    """Testing configuration."""

    TESTING = True
    WTF_CSRF_ENABLED = False  # Simplified for programmatic API testing where appropriate
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://postgres:postgres@localhost:5432/tallyo_test",
    )


class ProductionConfig(Config):
    """Production configuration."""

    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = True
    TRUST_PROXY_HEADERS = True
    TRUSTED_ORIGINS = _parse_trusted_origins(os.environ.get("TRUSTED_ORIGINS"))
    WTF_CSRF_SSL_STRICT = not bool(TRUSTED_ORIGINS)
    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.environ.get("DATABASE_URL"))
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
    }

    @classmethod
    def init_app(cls, app):
        assert os.environ.get("SECRET_KEY"), "SECRET_KEY environment variable must be set in production"
        database_url = _normalize_database_url(os.environ.get("DATABASE_URL"))
        assert database_url, "DATABASE_URL environment variable must be set in production"
        app.config["SQLALCHEMY_DATABASE_URI"] = database_url
        trusted_origins = _parse_trusted_origins(os.environ.get("TRUSTED_ORIGINS"))
        app.config["TRUSTED_ORIGINS"] = trusted_origins
        app.config["WTF_CSRF_SSL_STRICT"] = not bool(trusted_origins)


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
