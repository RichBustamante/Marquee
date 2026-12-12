"""Runtime configuration, read from environment variables prefixed with ``MRM_``."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MRM_", env_file=".env", extra="ignore")

    # Storage
    database_url: str = "sqlite:///./data/marquee.db"

    # Auth / sessions
    secret_key: str = ""
    """JWT signing key. If empty, one is generated and persisted to ``secret_key_file``."""
    secret_key_file: str = "./data/secret.key"
    token_expire_minutes: int = 60 * 24 * 7
    cookie_secure: bool = False
    """Set to true when serving over HTTPS (e.g. behind a reverse proxy with TLS)."""

    # First-run admin account (only used when the database has no users)
    admin_username: str = "admin"
    admin_password: str = ""
    """If empty on first run, a random password is generated and printed to the log."""

    # Login brute-force protection
    login_max_attempts: int = 5
    login_window_seconds: int = 300

    # Metadata / poster lookup
    jellyseerr_url: str = ""
    """Base URL of your Jellyseerr server, e.g. http://jellyseerr:5055. Used for movies and shows."""
    jellyseerr_api_key: str = ""
    """Jellyseerr API key (Settings -> General -> API Key)."""
    chaptarr_url: str = ""
    """Base URL of your Chaptarr server, e.g. http://chaptarr:8789. Used for ebooks and audiobooks."""
    chaptarr_api_key: str = ""
    """Chaptarr API key (Settings -> General -> Security -> API Key)."""
    metadata_timeout: float = 8.0

    # Frontend
    static_dir: str = ""
    """Directory containing the built frontend (index.html). Empty disables static serving."""


@lru_cache
def get_settings() -> Settings:
    return Settings()
