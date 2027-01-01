"""Application configuration for BriefReady."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

PLACEHOLDER_SECRET_KEYS = {
    "",
    "replace-this-with-a-long-random-secret-key",
    "change-me",
    "your-secret-key",
}


def _resolve_path(raw_path: str | None, default_relative: Path) -> str:
    """Resolve a path relative to project root if not absolute."""
    if not raw_path or not raw_path.strip():
        return str(BASE_DIR / default_relative)
    candidate = Path(raw_path.strip())
    if candidate.is_absolute():
        return str(candidate)
    return str(BASE_DIR / candidate)


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(value: str | None, default: int, minimum: int = 1) -> int:
    if value is None or not value.strip():
        return default
    try:
        parsed = int(value.strip())
        return max(parsed, minimum)
    except ValueError:
        return default


class Config:
    """Base configuration shared across environments."""

    APP_NAME = "BriefReady"
    STAGE = "AI Project Planning & Collaboration Platform"

    _RAW_SECRET_KEY = (os.environ.get("SECRET_KEY") or "").strip()
    HAS_PERSISTENT_SECRET_KEY = _RAW_SECRET_KEY not in PLACEHOLDER_SECRET_KEYS
    SECRET_KEY = _RAW_SECRET_KEY if HAS_PERSISTENT_SECRET_KEY else secrets.token_hex(32)

    DEBUG = _as_bool(os.environ.get("FLASK_DEBUG"), default=False)
    TESTING = False

    DATABASE_PATH = _resolve_path(
        os.environ.get("DATABASE_PATH"),
        Path("database") / "briefready.db",
    )

    # Reverse proxy support (enable only behind a trusted proxy such as Render/Nginx)
    TRUST_PROXY_HEADERS = _as_bool(os.environ.get("TRUST_PROXY_HEADERS"), default=False)

    # Cookie & session security defaults
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _as_bool(os.environ.get("SESSION_COOKIE_SECURE"), default=False)

    # AI service integration placeholders (local rule-based engine active by default)
    AI_PROVIDER = (os.environ.get("AI_PROVIDER") or "").strip().lower()
    AI_API_KEY = (os.environ.get("AI_API_KEY") or "").strip()
    AI_MODEL = (os.environ.get("AI_MODEL") or "").strip()
    AI_TIMEOUT_SECONDS = _as_int(os.environ.get("AI_TIMEOUT_SECONDS"), default=30, minimum=1)

    # Server defaults
    HOST = os.environ.get("HOST", "127.0.0.1")
    PORT = _as_int(os.environ.get("PORT"), default=5000, minimum=1)

    # Upload folder for freelancer website preview images (override via UPLOAD_FOLDER for persistent disks)
    UPLOAD_FOLDER = _resolve_path(
        os.environ.get("UPLOAD_FOLDER"),
        Path("static") / "uploads" / "designs",
    )
    # Private attachment storage outside static/ so all downloads require authorization
    ATTACHMENT_FOLDER = _resolve_path(
        os.environ.get("ATTACHMENT_FOLDER"),
        Path("instance") / "attachments",
    )
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB limit
    ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
    ALLOWED_ATTACHMENT_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".txt"}

    # Seed clearly labeled sample demo designs for discovery testing
    ENABLE_DEMO_SEED = _as_bool(os.environ.get("ENABLE_DEMO_SEED"), default=True)

    # India-first localization defaults
    DEFAULT_CURRENCY = "INR"
    TIMEZONE = "Asia/Kolkata"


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

    ENV_IS_PRODUCTION = True
    DEBUG = False
    SESSION_COOKIE_SECURE = _as_bool(os.environ.get("SESSION_COOKIE_SECURE"), default=True)


CONFIG_BY_NAME = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(config_name: str | None = None) -> type[Config]:
    """Return the config class matching config_name or FLASK_ENV."""
    env_name = (config_name or os.environ.get("FLASK_ENV") or "development").strip().lower()
    return CONFIG_BY_NAME.get(env_name, DevelopmentConfig)
