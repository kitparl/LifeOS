"""OAuth protected resource. All authorization flows and consent live at the issuer."""

import hashlib
import json
import logging
import secrets
from dataclasses import dataclass

import httpx
from pydantic import BaseModel, ConfigDict, StrictBool, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.timezone import utc_now

from .config import Grant, Policy
from .keys import KEY_PREFIX, find_grant

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Principal:
    grant: Grant
    scopes: frozenset[str]


class Introspection(BaseModel):
    model_config = ConfigDict(strict=True)

    active: StrictBool
    iss: str
    sub: str
    aud: str | list[str]
    client_id: str
    exp: int
    nbf: int | None = None
    scope: str
    token_type: str
    token_use: str = "access"


def reject(*claims: str) -> None:
    """Name the failed checks so a provider can be configured. Never log claim values or the token."""
    logger.warning(json.dumps({"event": "mcp_token", "rejected": sorted(set(claims))}))


def _is_active(response: httpx.Response) -> bool:
    return response.json().get("active") is True


async def authenticate(
    policy: Policy, http: httpx.AsyncClient, token: str, factory: async_sessionmaker[AsyncSession] | None = None
) -> Principal | None:
    if not token or len(token) > 8192 or not token.isascii() or any(ch.isspace() for ch in token):
        return None
    if token.startswith(KEY_PREFIX):
        digest = hashlib.sha256(token.encode()).hexdigest()
        for grant in policy.grants:
            if (
                grant.key_sha256
                and secrets.compare_digest(digest, grant.key_sha256)
                and grant.expires_at
                and grant.expires_at > utc_now()
            ):
                return Principal(grant, grant.scopes)
        if policy.user_keys and factory:
            async with factory() as db:
                grant = await find_grant(db, digest)
            return Principal(grant, grant.scopes) if grant else None
        return None

    provider = policy.oauth
    if provider is None:
        return None
    response = await http.post(
        provider.introspection_url,
        auth=(provider.client_id, provider.client_secret.get_secret_value()),
        data={"token": token, "token_type_hint": "access_token"},
    )
    response.raise_for_status()
    try:
        claims = Introspection.model_validate_json(response.content)
    except ValidationError as exc:
        # An inactive token usually comes back as {"active": false} with no other claims.
        missing = [str(e["loc"][0]) if e["loc"] else "response" for e in exc.errors()]
        reject(*(missing if "active" in missing or "response" in missing or _is_active(response) else ["active"]))
        return None
    audiences = [claims.aud] if isinstance(claims.aud, str) else claims.aud
    now = utc_now()
    valid = {
        "active": claims.active,
        "iss": claims.iss == provider.issuer,
        "aud": policy.resource in audiences,
        "exp": claims.exp > now.timestamp(),
        "nbf": claims.nbf is None or claims.nbf <= now.timestamp(),
        "token_type": claims.token_type.lower() == "bearer",
        "token_use": claims.token_use in ("access", "access_token"),
    }
    if not all(valid.values()):
        reject(*(name for name, ok in valid.items() if not ok))
        return None
    for grant in policy.grants:
        if (
            grant.subject == claims.sub
            and grant.client_id == claims.client_id
            and (grant.expires_at is None or grant.expires_at > now)
        ):
            return Principal(grant, grant.scopes.intersection(claims.scope.split()))
    # The token is genuine but no current grant has this subject and client_id.
    reject("grant")
    return None
