"""Trusted operator policy. No default credentials, grants, tools or origins."""

import re
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator
from typing_extensions import Self

Name = Annotated[str, Field(min_length=1, max_length=256)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class PolicyModel(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, frozen=True)


def https_url(value: str) -> str:
    url = urlsplit(value)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
        or any(char in value for char in '\\" \r\n\t')
    ):
        raise ValueError("Expected an absolute HTTPS URL without credentials, query or fragment")
    return value


def is_loopback(value: str) -> bool:
    """Plain HTTP never leaves the machine here, so local development works without a certificate."""
    return bool(re.fullmatch(r"http://(127\.0\.0\.1|localhost)(:\d{1,5})?", value))


class OAuth(PolicyModel):
    issuer: Name
    introspection_url: Name
    client_id: Name
    client_secret: SecretStr = Field(min_length=1)

    _https = field_validator("issuer", "introspection_url")(https_url)


class Cancellation(PolicyModel):
    event_id: Name
    updated_at: AwareDatetime
    expires_at: AwareDatetime


class Grant(PolicyModel):
    # client_id is also the local connection name for a standalone API key.
    client_id: Name
    user_id: str = Field(min_length=1, max_length=36)
    subject: Name | None = None
    key_sha256: Digest | None = None
    expires_at: AwareDatetime | None = None
    scopes: frozenset[Name] = Field(min_length=1)
    cancellation: Cancellation | None = None

    @model_validator(mode="after")
    def check_identity(self) -> Self:
        if bool(self.subject) == bool(self.key_sha256) or (self.key_sha256 and not self.expires_at):
            raise ValueError("Specify one OAuth subject or an expiring API key digest")
        return self


class Policy(PolicyModel):
    origin: Name
    oauth: OAuth | None = None
    grants: tuple[Grant, ...] = ()
    # Also accept keys that users create in Integrations. Everything else in this policy still caps them.
    user_keys: bool = False
    domains: frozenset[Name] = Field(min_length=1)
    disabled_tools: frozenset[Name] = frozenset()
    sensitive_tools: frozenset[Name] = frozenset()
    writes: bool = False
    browser_origins: frozenset[Name] = frozenset()
    requests_per_minute: int = Field(default=60, ge=1, le=600)
    audit_days: int = Field(default=30, ge=1, le=365)

    @model_validator(mode="after")
    def validate_policy(self) -> Self:
        for value in (self.origin, *self.browser_origins):
            if value == self.origin and is_loopback(value):
                continue
            if urlsplit(https_url(value)).path:
                raise ValueError("Origins cannot contain paths or trailing slashes")
        if not self.grants and not self.user_keys:
            raise ValueError("Specify at least one grant or enable user keys")
        identities = {(g.subject, g.client_id) if g.subject else g.key_sha256 for g in self.grants}
        if len(identities) != len(self.grants) or (not self.oauth and any(g.subject for g in self.grants)):
            raise ValueError("Duplicate grant or missing OAuth configuration")
        return self

    @property
    def resource(self) -> str:
        return self.origin + "/mcp"


def load_policy(filename: str) -> Policy:
    try:
        return Policy.model_validate_json(Path(filename).read_bytes())
    except (OSError, ValueError):
        # Never include operator inputs or secret-bearing validation traces.
        raise RuntimeError("Invalid or unreadable MCP_CONFIG_FILE") from None
