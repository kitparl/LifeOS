from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing_extensions import Self

_DEV_ENVS = frozenset({"dev", "development", "local"})
_DEFAULT_SECRET_KEY = "dev-secret-change-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    app_name: str = "LifeOS API"
    app_env: str = Field(default="production", validation_alias="ENV")
    database_url: str = "sqlite+aiosqlite:///./lifeos_dev.db"
    secret_key: str = _DEFAULT_SECRET_KEY
    # Lets users create their own MCP keys in Integrations. Needs PUBLIC_BASE_URL outside development.
    mcp_enabled: bool = False
    # Optional operator policy file for MCP (OAuth, tool limits). It also caps what users' own keys can do.
    mcp_config_file: str = ""
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30
    cors_origins: str = "http://localhost:4200"
    cookie_secure: bool | None = Field(default=None, validation_alias="COOKIE_SECURE")
    google_client_id: str = ""
    # Google Calendar integration only (OAuth authorization-code flow). Login does not use these.
    google_client_secret: str = Field(default="", validation_alias="GOOGLE_CLIENT_SECRET")
    # Frontend URL Google redirects back to, e.g. https://lifeos.example.com/integrations
    google_calendar_redirect_uri: str = Field(default="", validation_alias="GOOGLE_CALENDAR_REDIRECT_URI")
    github_client_id: str = ""
    s3_bucket: str = ""
    s3_region: str = "us-east-1"
    s3_endpoint_url: str = ""
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    upload_dir: str = "./uploads"
    # Real map background for the travel PDF guides. Defaults to OpenStreetMap's public tiles, which are meant for
    # light use; point `travel_map_tile_url` at a keyed provider ({z}/{x}/{y} template) for heavier use.
    travel_map_tiles: bool = Field(default=True, validation_alias="TRAVEL_MAP_TILES")
    travel_map_tile_url: str = Field(
        default="https://tile.openstreetmap.org/{z}/{x}/{y}.png", validation_alias="TRAVEL_MAP_TILE_URL"
    )
    travel_map_attribution: str = Field(
        default="(c) OpenStreetMap contributors", validation_alias="TRAVEL_MAP_ATTRIBUTION"
    )
    max_upload_bytes: int = 10 * 1024 * 1024
    storage_backend: str = "local"  # local | s3
    allowed_upload_types: str = (
        "image/png,image/jpeg,image/webp,image/gif,image/bmp,image/tiff,"
        "application/pdf,"
        "text/plain,text/markdown,text/csv,application/json,text/xml,"
        "application/msword,"
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document,"
        "application/vnd.ms-excel,"
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,"
        "application/vnd.ms-powerpoint,"
        "application/vnd.openxmlformats-officedocument.presentationml.presentation,"
        "application/vnd.oasis.opendocument.text,"
        "application/vnd.oasis.opendocument.spreadsheet,"
        "application/vnd.oasis.opendocument.presentation,"
        "application/rtf,"
        "video/mp4,video/webm,"
        "audio/mp4,audio/mpeg,audio/ogg,audio/webm,audio/x-m4a,audio/x-wav"
    )
    user_storage_quota_bytes: int = 1 * 1024 * 1024 * 1024  # 1 GiB
    uploads_per_hour: int = 100
    download_token_ttl_seconds: int = 300
    file_purge_after_days: int = 30
    # --- Document preview (Office -> PDF conversion via headless LibreOffice) ---
    preview_cache_dir: str = "./cache/document_previews"
    preview_max_file_bytes: int = 25 * 1024 * 1024
    conversion_timeout_seconds: int = 60
    openai_api_key: str = ""
    ai_chat_model: str = "gpt-4o-mini"
    ai_embedding_model: str = "text-embedding-3-small"
    # Fernet key (url-safe base64-encoded 32 bytes) for encrypting integration secrets at rest.
    # Required in production. In development, if empty, a stable key is derived from secret_key.
    # Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Production APIs that handle bot tokens MUST be served over HTTPS (TLS terminated at reverse proxy).
    integration_enc_key: str = Field(default="", validation_alias="INTEGRATION_ENC_KEY")
    # Public HTTPS base URL of this API (no trailing slash), used for Telegram setWebhook.
    # Example: https://lifeos.example.com
    public_base_url: str = Field(default="", validation_alias="PUBLIC_BASE_URL")
    # Dev fallback: long-poll getUpdates instead of (or alongside) webhooks.
    telegram_polling_enabled: bool = Field(default=False, validation_alias="TELEGRAM_POLLING_ENABLED")
    # Registration gate: single admin who can unlock /register and /add-new-user.
    # Password must be a bcrypt hash (never plaintext). Generate with:
    #   python -c "import bcrypt; print(bcrypt.hashpw(b'YOUR_PASSWORD', bcrypt.gensalt()).decode())"
    admin_gate_email: str = Field(default="", validation_alias="ADMIN_GATE_EMAIL")
    admin_gate_password_hash: str = Field(default="", validation_alias="ADMIN_GATE_PASSWORD_HASH")
    # --- News (FreeNewsAPI proxy; needs an API key since 2026-11-01) ---
    freenews_api_base_url: str = Field(default="https://freenewsapi.ai", validation_alias="FREENEWS_API_BASE_URL")
    # Server-wide fallback for callers without their own key (e.g. anonymous Explore visitors).
    # A key saved in Integrations → FreeNewsAPI takes precedence.
    freenews_api_key: str = Field(default="", validation_alias="FREENEWS_API_KEY")
    # Unsaved (archived) news articles are purged this many days after archiving.
    article_retention_days: int = Field(default=30, ge=1, validation_alias="ARTICLE_RETENTION_DAYS")
    news_proxy_per_minute: int = Field(default=60, ge=1, validation_alias="NEWS_PROXY_PER_MINUTE")
    news_writes_per_hour: int = Field(default=300, ge=1, validation_alias="NEWS_WRITES_PER_HOUR")
    # --- Garmin activity import (.fit files and Garmin export archives; untrusted uploads) ---
    garmin_import_max_fit_bytes: int = Field(default=20 * 1024 * 1024, ge=1024, validation_alias="GARMIN_IMPORT_MAX_FIT_BYTES")
    garmin_import_max_archive_bytes: int = Field(default=500 * 1024 * 1024, ge=1024, validation_alias="GARMIN_IMPORT_MAX_ARCHIVE_BYTES")
    garmin_import_max_files: int = Field(default=20, ge=1, le=100, validation_alias="GARMIN_IMPORT_MAX_FILES")
    garmin_import_max_archive_entries: int = Field(default=20000, ge=1, validation_alias="GARMIN_IMPORT_MAX_ARCHIVE_ENTRIES")
    garmin_import_max_uncompressed_bytes: int = Field(default=2 * 1024**3, ge=1024, validation_alias="GARMIN_IMPORT_MAX_UNCOMPRESSED_BYTES")
    garmin_import_max_entry_bytes: int = Field(default=50 * 1024 * 1024, ge=1024, validation_alias="GARMIN_IMPORT_MAX_ENTRY_BYTES")
    fit_parse_max_messages: int = Field(default=1_000_000, ge=1000, validation_alias="FIT_PARSE_MAX_MESSAGES")
    fit_parse_max_seconds: float = Field(default=20.0, gt=0, validation_alias="FIT_PARSE_MAX_SECONDS")
    # --- DSA practice (go-judge sandbox, internal only; empty URL disables judging) ---
    dsa_judge_url: str = Field(default="", validation_alias="DSA_JUDGE_URL")
    dsa_judge_token: str = Field(default="", validation_alias="DSA_JUDGE_TOKEN")
    dsa_judge_concurrency: int = Field(default=2, ge=1, le=4, validation_alias="DSA_JUDGE_CONCURRENCY")
    dsa_judge_timeout_seconds: int = Field(default=30, ge=5, le=120, validation_alias="DSA_JUDGE_TIMEOUT_SECONDS")
    dsa_run_per_minute: int = Field(default=20, ge=1, validation_alias="DSA_RUN_PER_MINUTE")
    dsa_submit_per_minute: int = Field(default=10, ge=1, validation_alias="DSA_SUBMIT_PER_MINUTE")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if not value:
            return value
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+asyncpg://", 1)
        if value.startswith("postgresql://") and "+asyncpg" not in value:
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return value

    @model_validator(mode="after")
    def apply_env_defaults(self) -> Self:
        if self.cookie_secure is None:
            self.cookie_secure = self.is_production
        if self.dsa_judge_url.strip() and not self.dsa_judge_token.strip():
            raise ValueError("DSA_JUDGE_TOKEN must be set when DSA_JUDGE_URL is set")
        if self.is_production:
            if self.secret_key == _DEFAULT_SECRET_KEY:
                raise ValueError("SECRET_KEY must be set to a unique non-default value when ENV is production")
            if not (self.integration_enc_key or "").strip():
                raise ValueError(
                    "INTEGRATION_ENC_KEY must be set when ENV is production "
                    "(do not derive encryption from SECRET_KEY in production)"
                )
        return self

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() in _DEV_ENVS

    @property
    def is_production(self) -> bool:
        return not self.is_development

    @property
    def mcp_origin(self) -> str:
        """Origin MCP clients connect to. Development falls back to the local server."""
        fallback = "http://127.0.0.1:8000" if self.is_development else ""
        return self.public_base_url.strip().rstrip("/") or fallback

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
