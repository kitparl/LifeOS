from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class KeyCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=60)
    domains: list[str] = Field(min_length=1, max_length=20)
    write: bool = False
    expires_in_days: Literal[30, 90, 365] = 90


class KeyInfo(BaseModel):
    id: str
    name: str
    domains: list[str]
    write: bool
    created_at: datetime
    expires_at: datetime


class KeyCreated(KeyInfo):
    # The only response that ever contains the key.
    key: str


class DomainInfo(BaseModel):
    name: str
    writable: bool
    private: bool


class McpStatus(BaseModel):
    enabled: bool
    url: str | None = None
    domains: list[DomainInfo] = []
    keys: list[KeyInfo]


CALLBACK = "https://chatgpt.com/connector_platform_oauth_redirect"


class ClientCreate(KeyCreate):
    redirect_uri: str = Field(
        default=CALLBACK,
        max_length=256,
        pattern=r"^https://chatgpt\.com/(connector_platform_oauth_redirect|connector/oauth/[A-Za-z0-9_-]+)$",
    )


class ClientInfo(KeyInfo):
    authorized: bool


class ClientCreated(ClientInfo):
    client_secret: str


class ChatGPTStatus(BaseModel):
    enabled: bool
    url: str | None = None
    domains: list[DomainInfo] = []
    clients: list[ClientInfo]


class ConsentRequest(BaseModel):
    query: str = Field(min_length=1, max_length=8192)
    decision: Literal["review", "allow", "deny"]


class ConsentResult(BaseModel):
    client: ClientInfo
    offline: bool
    redirect: str | None = None
