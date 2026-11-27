"""Application settings, loaded from environment variables / `.env`."""

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_KEY = "change-me-this-is-not-a-real-secret-key"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Application ---
    app_name: str = "Yumgo"
    app_env: str = "development"
    debug: bool = True
    log_level: str = "INFO"
    #: Emit one JSON object per log line, for shipping into a log aggregator.
    log_json: bool = False

    # --- Database ---
    database_url: str = "sqlite:///./yumgo.db"

    # --- Security ---
    secret_key: str = DEFAULT_SECRET_KEY
    jwt_algorithm: str = "HS256"
    #: Access tokens are short-lived because they cannot be revoked; the
    #: refresh token is the thing that actually carries the session.
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    remember_me_refresh_expire_days: int = 30

    #: Cookie carrying the refresh token. HttpOnly, so JavaScript (and any XSS)
    #: cannot read it.
    refresh_cookie_name: str = "yumgo_refresh"
    csrf_cookie_name: str = "yumgo_csrf"
    csrf_header_name: str = "X-CSRF-Token"
    #: Set false only for local HTTP development.
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    #: Leave empty to scope cookies to the exact host serving the API.
    cookie_domain: str = ""

    # --- Rate limiting ---
    rate_limit_enabled: bool = True
    #: Requests per window for general authenticated API traffic.
    rate_limit_default: str = "300/minute"
    #: Deliberately tight: these are the endpoints worth brute-forcing.
    rate_limit_login: str = "10/minute"
    rate_limit_register: str = "5/minute"
    rate_limit_refresh: str = "60/minute"
    rate_limit_invite: str = "30/minute"
    rate_limit_upload: str = "20/minute"
    #: Trust `X-Forwarded-For` only when a reverse proxy you control sets it.
    trust_proxy_headers: bool = False

    # --- CORS ---
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    #: Public origin of the frontend, used to build shareable invite links.
    frontend_url: str = "http://localhost:5173"

    # --- API documentation ---
    #: Swagger is served from /api/docs. Off by default outside development.
    enable_docs: bool = True

    # --- Escrow ---
    invite_expire_hours: int = 72
    ws_ticket_expire_seconds: int = 60

    # --- Chat uploads ---
    upload_dir: str = "./uploads"
    max_upload_bytes: int = 5 * 1024 * 1024

    # --- System escrow admin ---
    escrow_admin_username: str = "escrow_admin"
    escrow_admin_email: str = "admin@yumgo.com"
    escrow_admin_password: str = "admin123123123"

    # --- Seeded staff account ---
    #: Created by `python -m app.cli seed-admin`. Never auto-created on boot:
    #: a login that appears without anyone asking for it is a back door.
    seed_admin_username: str = "admin"
    seed_admin_email: str = "yumgo.admin@gmail.com"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @model_validator(mode="after")
    def guard_production_secrets(self) -> "Settings":
        """Refuse to boot in production with an unsafe configuration.

        Each of these is a foot-gun that is silent until it is exploited, so
        the process failing to start is the cheapest possible failure mode.
        """
        if not self.is_production:
            return self

        if self.secret_key == DEFAULT_SECRET_KEY:
            raise ValueError(
                "SECRET_KEY is still the default. Generate one with: "
                'python -c "import secrets; print(secrets.token_urlsafe(64))"'
            )
        if len(self.secret_key) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters in production.")
        if self.debug:
            raise ValueError("DEBUG must be false in production.")
        if not self.cookie_secure:
            raise ValueError(
                "COOKIE_SECURE must be true in production so the refresh cookie "
                "is never sent over plain HTTP."
            )
        if any(origin.startswith("http://") for origin in self.cors_origin_list):
            raise ValueError("CORS_ORIGINS must be https:// in production.")
        if self.frontend_url.startswith("http://"):
            raise ValueError("FRONTEND_URL must be https:// in production.")
        if "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS cannot be a wildcard in production.")
        # This account can confirm payments and release funds, so a guessable
        # password here is a total compromise, not a minor one.
        if self.escrow_admin_password and len(self.escrow_admin_password) < 12:
            raise ValueError(
                "ESCROW_ADMIN_PASSWORD must be at least 12 characters in production. "
                "It signs in to an account that can release escrowed funds."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Cached so the `.env` file is only parsed once per process."""
    return Settings()


settings = get_settings()
