from datetime import datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator

from app.modules.ai.adapters.base import MODEL_ID_PATTERN


class IntegrationProviderInfo(BaseModel):
    provider: str
    display_name: str
    description: str
    oauth_required: bool
    # "ai" providers render in the Integrations page's AI Integration section.
    group: Literal["general", "ai", "language", "news"] = "general"


class IntegrationCreate(BaseModel):
    provider: str
    display_name: str | None = None
    enabled: bool = False
    config_json: str | None = None


class IntegrationUpdate(BaseModel):
    display_name: str | None = None
    enabled: bool | None = None
    config_json: str | None = None


class IntegrationResponse(BaseModel):
    id: str
    provider: str
    display_name: str
    enabled: bool
    config_json: str | None
    status: str
    last_sync_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class IntegrationSyncResponse(BaseModel):
    provider: str
    status: str
    message: str
    synced_at: datetime


class TelegramConfigUpdate(BaseModel):
    bot_token: str | None = Field(default=None, max_length=200)
    chat_id: str | None = Field(default=None, max_length=64)
    enabled: bool | None = None
    notify_on: list[str] | None = None
    digest_enabled: bool | None = None
    digest_time: str | None = Field(default=None, max_length=5)
    digest_frequency: str | None = Field(default=None, max_length=16)
    digest_weekday: int | None = Field(default=None, ge=0, le=6)
    timezone: str | None = Field(default=None, max_length=64)
    morning_enabled: bool | None = None
    morning_time: str | None = Field(default=None, max_length=5)
    midday_enabled: bool | None = None
    midday_time: str | None = Field(default=None, max_length=5)
    night_enabled: bool | None = None
    night_time: str | None = Field(default=None, max_length=5)
    weekly_enabled: bool | None = None
    weekly_time: str | None = Field(default=None, max_length=5)
    weekly_weekday: int | None = Field(default=None, ge=0, le=6)
    ai_briefing_enabled: bool | None = None
    ai_briefing_time: str | None = Field(default=None, max_length=5)
    birthday_reminders_enabled: bool | None = None
    immutable_reminders_enabled: bool | None = None
    routine_reminders_enabled: bool | None = None


class TelegramConfigStatus(BaseModel):
    connection_id: str
    provider: str = "telegram"
    enabled: bool
    status: str
    configured: bool
    bot_token_masked: str | None = None
    chat_id: str | None = None
    last_sync_at: datetime | None = None
    last_digest_at: datetime | None = None
    notify_on: list[str] = Field(default_factory=list)
    digest_enabled: bool = False
    digest_time: str = "06:00"
    digest_frequency: str = "daily"
    digest_weekday: int = 0
    timezone: str = "Asia/Kolkata"
    morning_enabled: bool = True
    morning_time: str = "06:00"
    midday_enabled: bool = True
    midday_time: str = "12:30"
    night_enabled: bool = True
    night_time: str = "22:00"
    weekly_enabled: bool = True
    weekly_time: str = "18:00"
    weekly_weekday: int = 6
    ai_briefing_enabled: bool = False
    ai_briefing_time: str = "08:00"
    birthday_reminders_enabled: bool = True
    immutable_reminders_enabled: bool = True
    routine_reminders_enabled: bool = True
    webhook_configured: bool = False
    webhook_url: str | None = None
    # Next fire time per cron job type as currently registered in the scheduler.
    next_runs: dict[str, datetime | None] = Field(default_factory=dict)
    # Set when preferences were stored but the scheduler could not be updated.
    scheduler_warning: str | None = None


class ReportRunResponse(BaseModel):
    id: str
    job_type: str
    job_id: str
    status: str
    skip_reason: str | None = None
    error: str | None = None
    sections_json: str | None = None
    dedupe_key: str | None = None
    message_chars: int | None = None
    scheduled_for: datetime | None = None
    started_at: datetime
    finished_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TelegramWebhookStatus(BaseModel):
    configured: bool
    url: str | None = None
    pending_update_count: int | None = None
    last_error_message: str | None = None
    detail: str = ""


class TelegramWebhookRegisterResponse(BaseModel):
    ok: bool
    detail: str
    webhook_url: str | None = None



class TelegramTestResponse(BaseModel):
    ok: bool
    detail: str
    bot_username: str | None = None


class DetectChatIdRequest(BaseModel):
    """Optional token override so chat id can be detected before saving."""

    bot_token: str | None = Field(default=None, max_length=200)


class ChatCandidate(BaseModel):
    chat_id: str
    type: str | None = None
    title: str | None = None
    username: str | None = None


class DetectChatIdResponse(BaseModel):
    candidates: list[ChatCandidate]
    detail: str


class DigestResponse(BaseModel):
    sent: bool
    detail: str
    sections: dict[str, int] = Field(default_factory=dict)


class GitHubConfigUpdate(BaseModel):
    token: str | None = Field(default=None, max_length=200)
    repo: str | None = Field(default=None, max_length=400)
    branch: str | None = Field(default=None, max_length=64)
    base_path: str | None = Field(default=None, max_length=200)
    enabled: bool | None = None
    notify_github_sync_in_app: bool | None = None
    notify_github_sync_telegram: bool | None = None


class GitHubConfigStatus(BaseModel):
    connection_id: str
    provider: str = "github"
    enabled: bool
    status: str
    configured: bool
    token_masked: str | None = None
    repo: str | None = None
    branch: str = "main"
    base_path: str = ""
    notify_github_sync_in_app: bool = False
    notify_github_sync_telegram: bool = False
    last_sync_at: datetime | None = None


class GitHubTestResponse(BaseModel):
    ok: bool
    detail: str
    repo_full_name: str | None = None
    branch: str | None = None
    can_push: bool | None = None


class GitHubSyncResponse(BaseModel):
    status: str
    message: str
    md_path: str | None = None
    synced_at: datetime | None = None
    remote_commit_sha: str | None = None


class SectionSyncStatus(BaseModel):
    section_id: str
    status: str
    synced_at: datetime | None = None
    last_error: str | None = None


class SubjectSectionSyncStatusResponse(BaseModel):
    sections: list[SectionSyncStatus]


class AiProviderConfigUpdate(BaseModel):
    """Blank/omitted api_key keeps the stored key. Omitted fields are left unchanged."""

    api_key: str | None = Field(default=None, max_length=512)
    enabled: bool | None = None
    default_model: str | None = Field(default=None, max_length=80, pattern=MODEL_ID_PATTERN)
    # Accept a default_model that is not in the cached catalog (e.g. a just-released model).
    custom_model: bool = False
    base_url: str | None = Field(default=None, max_length=300)

    @field_validator("base_url")
    @classmethod
    def _https_base_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        parsed = urlparse(value.strip())
        if parsed.scheme != "https" or not parsed.netloc or parsed.query or parsed.fragment:
            raise ValueError("base_url must be an https:// URL without query or fragment")
        return value.strip().rstrip("/")


class AiProviderConfigStatus(BaseModel):
    """Public status: the API key is only ever returned masked."""

    connection_id: str
    provider: str
    display_name: str
    enabled: bool
    status: str
    configured: bool
    api_key_masked: str | None = None
    default_model: str | None = None
    base_url: str | None = None
    supports_base_url: bool = False
    # False for vendors without a model-listing API (models are added manually).
    supports_model_listing: bool = True
    last_tested_at: datetime | None = None
    last_test_ok: bool | None = None
    models_refreshed_at: datetime | None = None
    model_count: int = 0
    models_refresh_error: str | None = None


class AiProviderTestResponse(BaseModel):
    ok: bool
    detail: str
    model: str | None = None


class WordnikConfigUpdate(BaseModel):
    """Blank/omitted api_key keeps the stored key."""

    api_key: str | None = Field(default=None, max_length=256)
    enabled: bool | None = None


class WordnikConfigStatus(BaseModel):
    """Public status: the API key is only ever returned masked."""

    connection_id: str
    enabled: bool
    status: str
    configured: bool
    api_key_masked: str | None = None
    last_tested_at: datetime | None = None
    last_test_ok: bool | None = None
    usage_remaining_pct: int | None = None


class WordnikTestResponse(BaseModel):
    ok: bool
    detail: str


class NewsProviderConfigUpdate(BaseModel):
    """Shared by every news provider's card. A non-blank api_key is added to the provider's keys."""

    api_key: str | None = Field(default=None, max_length=256)
    enabled: bool | None = None
    public_access: bool | None = None  # admin only


class NewsProviderKeyStatus(BaseModel):
    """One stored key: only ever returned masked. `id` is a non-reversible fingerprint for removal."""

    id: str
    masked: str
    state: Literal["ok", "rate_limited", "quota_exhausted", "invalid"]
    retry_at: datetime | None = None
    # Last quota reading from the vendor (None until the key has been used or tested this month).
    quota_remaining: int | None = None
    quota_limit: int | None = None
    quota_renews_at: datetime | None = None


class NewsProviderConfigStatus(BaseModel):
    """Public status. Keys are tried in the listed order; a failing key is skipped until `retry_at`."""

    connection_id: str
    enabled: bool
    status: str
    configured: bool
    keys: list[NewsProviderKeyStatus] = Field(default_factory=list)
    last_tested_at: datetime | None = None
    last_test_ok: bool | None = None
    public_access: bool = False
    can_share: bool = False  # the caller is an admin, so may change public_access


class NewsProviderTestResponse(BaseModel):
    ok: bool
    detail: str


class GoogleMapsConfigUpdate(BaseModel):
    """Blank/omitted api_key keeps the stored key."""

    api_key: str | None = Field(default=None, max_length=256)
    enabled: bool | None = None


class GoogleMapsConfigStatus(BaseModel):
    """Public status: the API key is only ever returned masked."""

    connection_id: str
    enabled: bool
    status: str
    configured: bool
    api_key_masked: str | None = None
    last_tested_at: datetime | None = None
    last_test_ok: bool | None = None


class GoogleMapsTestResponse(BaseModel):
    ok: bool
    detail: str


class AiModelItem(BaseModel):
    model_id: str
    display_name: str
    capabilities: list[str]
    # "fetched" from the vendor's model-list API, or "manual" (added by the user).
    source: str


class AiModelRef(BaseModel):
    model_id: str = Field(min_length=1, max_length=80, pattern=MODEL_ID_PATTERN)


class AiModelAdd(AiModelRef):
    capability: Literal["chat", "embedding"] = "chat"


class AiModelTestResponse(BaseModel):
    ok: bool
    detail: str
    model_id: str


class AiModelsResponse(BaseModel):
    provider: str
    models: list[AiModelItem]
    refreshed_at: datetime | None = None


class GoogleCalendarConfigUpdate(BaseModel):
    enabled: bool | None = None
    sync_direction: Literal["google_to_lifeos", "two_way"] | None = None


class GoogleCalendarConfigStatus(BaseModel):
    """Public status — never includes refresh/access tokens."""

    connection_id: str
    provider: str = "google_calendar"
    enabled: bool
    status: str
    configured: bool
    server_configured: bool
    sync_direction: str = "google_to_lifeos"
    can_write: bool = False
    last_sync_at: datetime | None = None
    last_sync_message: str | None = None
    last_sync_ok: bool | None = None


class GoogleCalendarOAuthStartResponse(BaseModel):
    auth_url: str


class GoogleCalendarOAuthCallback(BaseModel):
    code: str = Field(min_length=1, max_length=2048)
    state: str = Field(min_length=1, max_length=2048)
