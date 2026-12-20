"""REST API behind the MCP cards in Integrations. The MCP protocol itself is served by server.py."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import ConflictError, TooManyRequestsError
from app.core.rate_limit import SlidingWindowLimiter
from app.modules.auth.models import User

from .chatgpt import ChatGPTService
from .keys import BASE_DOMAIN, KeyService
from .schemas import (
    ChatGPTStatus,
    ClientCreate,
    ClientCreated,
    ConsentRequest,
    ConsentResult,
    DomainInfo,
    KeyCreate,
    KeyCreated,
    McpStatus,
)

if TYPE_CHECKING:
    from .server import Endpoint  # Loads the MCP SDK, which is only needed while MCP is on.

router = APIRouter(prefix="/integrations/mcp", tags=["mcp"])


def active_endpoint(request: Request) -> Endpoint | None:
    """The running endpoint, if it accepts keys that users create."""
    endpoint = request.app.state.mcp_endpoint
    return endpoint if endpoint and endpoint.policy.user_keys else None


@router.get("", response_model=McpStatus)
async def get_status(
    request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> McpStatus:
    keys = await KeyService(db).list_keys(user.id)
    endpoint = active_endpoint(request)
    if endpoint is None:
        return McpStatus(enabled=False, keys=keys)
    return McpStatus(enabled=True, url=endpoint.policy.resource, domains=available_domains(endpoint), keys=keys)


def available_domains(endpoint: Endpoint) -> list[DomainInfo]:
    grantable = endpoint.registry.grantable(endpoint.policy)
    private = endpoint.registry.sensitive_domains(endpoint.policy)
    return [
        DomainInfo(name=name, writable=f"{name}:write" in scopes, private=name in private)
        for name, scopes in grantable.items()
        if name != BASE_DOMAIN
    ]


@router.post("/keys", response_model=KeyCreated, status_code=status.HTTP_201_CREATED)
async def create_key(
    data: KeyCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> KeyCreated:
    endpoint = active_endpoint(request)
    if endpoint is None:
        raise ConflictError("MCP is off on this server")
    return await KeyService(db).create(user.id, data, endpoint.registry.grantable(endpoint.policy))


@router.delete("/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_key(key_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> None:
    await KeyService(db).revoke(user.id, key_id)


consent_limit = SlidingWindowLimiter(30, 60)


def require_chatgpt(request: Request, user: User, response: Response) -> Endpoint:
    endpoint = active_endpoint(request)
    if not endpoint or not endpoint.chatgpt:
        raise ConflictError("ChatGPT OAuth is off on this server")
    if not consent_limit.hit(user.id):
        raise TooManyRequestsError("Try again in one minute")
    response.headers["Cache-Control"] = "no-store"
    return endpoint


@router.get("/chatgpt")
async def chatgpt_status(
    request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> ChatGPTStatus:
    clients = await ChatGPTService(db).clients(user.id)
    endpoint = active_endpoint(request)
    if not endpoint or not endpoint.chatgpt:
        return ChatGPTStatus(enabled=False, clients=clients)
    return ChatGPTStatus(
        enabled=True, url=endpoint.policy.resource, domains=available_domains(endpoint), clients=clients
    )


@router.post("/chatgpt", status_code=status.HTTP_201_CREATED)
async def register_chatgpt(
    data: ClientCreate,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ClientCreated:
    endpoint = require_chatgpt(request, user, response)
    return await ChatGPTService(db).register(
        user.id, data, endpoint.policy.resource, endpoint.registry.grantable(endpoint.policy)
    )


@router.post("/chatgpt/consent")
async def chatgpt_consent(
    data: ConsentRequest,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConsentResult:
    endpoint = require_chatgpt(request, user, response)
    return await ChatGPTService(db).consent(user.id, data, endpoint.policy)


@router.delete("/chatgpt/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_chatgpt(
    client_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> None:
    await ChatGPTService(db).revoke(user.id, str(client_id))
