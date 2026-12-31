"""Application configuration for BriefReady."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _resolve_database_path(raw_path: str | None) -> str:
    """Resolve database path relative to project root if not absolute."""
    if not raw_path:
        return str(BASE_DIR / "database" / "briefready.db")
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return str(candidate)
    return str(BASE_DIR / candidate)


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Base configuration shared across environments."""

    APP_NAME = "BriefReady"
    STAGE = "Stage 2 — AI Requirement Clarification"

    # Generates an ephemeral key if SECRET_KEY is not set in local dev.
    # Set a persistent SECRET_KEY in .env for stable sessions across restarts.
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    HAS_PERSISTENT_SECRET_KEY = bool(os.environ.get("SECRET_KEY"))

    DEBUG = _as_bool(os.environ.get("FLASK_DEBUG"), default=False)
    TESTING = False

    DATABASE_PATH = _resolve_database_path(os.environ.get("DATABASE_PATH"))

    # Cookie & session security defaults
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _as_bool(os.environ.get("SESSION_COOKIE_SECURE"), default=False)

    # AI service integration placeholders (no mock fallback)
    AI_PROVIDER = (os.environ.get("AI_PROVIDER") or "").strip().lower()
    AI_API_KEY = (os.environ.get("AI_API_KEY") or "").strip()
    AI_MODEL = (os.environ.get("AI_MODEL") or "").strip()
    AI_TIMEOUT_SECONDS = int(os.environ.get("AI_TIMEOUT_SECONDS") or 30)

    # Server defaults
    HOST = os.environ.get("HOST", "127.0.0.1")
    PORT = int(os.environ.get("PORT", "5000"))

    # Upload folder placeholder for future design uploads
    UPLOAD_FOLDER = str(BASE_DIR / "static" / "uploads")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB limit


class DevelopmentConfig(Config):
    """Local development configuration."""

    DEBUG = _as_bool(os.environ.get("FLASK_DEBUG"), default=True)


class TestingConfig(Config):
    """Automated test configuration."""

    TESTING = True
    DEBUG = False
    DATABASE_PATH = ":memory:"
    SECRET_KEY = "test-secret-key-for-briefready"
    HAS_PERSISTENT_SECRET_KEY = True
    SESSION_COOKIE_SECURE = False


class ProductionConfig(Config):
    """Production configuration."""

    DEBUG = False
    SESSION_COOKIE_SECURE = True


CONFIG_BY_NAME = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(config_name: str | None = None) -> type[Config]:
    """Return the config class matching config_name or FLASK_ENV."""
    env_name = (config_name or os.environ.get("FLASK_ENV") or "development").strip().lower()
    return CONFIG_BY_NAME.get(env_name, DevelopmentConfig)
