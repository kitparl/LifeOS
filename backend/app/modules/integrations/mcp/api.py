"""REST API behind the Claude (MCP) card in Integrations. The MCP protocol itself is served by server.py."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import ConflictError
from app.modules.auth.models import User

from .keys import BASE_DOMAIN, KeyService
from .schemas import DomainInfo, KeyCreate, KeyCreated, McpStatus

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
    grantable = endpoint.registry.grantable(endpoint.policy)
    private = endpoint.registry.sensitive_domains(endpoint.policy)
    domains = [
        DomainInfo(name=name, writable=f"{name}:write" in scopes, private=name in private)
        for name, scopes in grantable.items()
        if name != BASE_DOMAIN
    ]
    return McpStatus(enabled=True, url=endpoint.policy.resource, domains=domains, keys=keys)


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
async def revoke_key(
    key_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> None:
    await KeyService(db).revoke(user.id, key_id)
