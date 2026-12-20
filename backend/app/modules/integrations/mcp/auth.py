"""OAuth protected resource. All authorization flows and consent live at the issuer."""

import hashlib
import secrets
from dataclasses import dataclass

import httpx
from pydantic import BaseModel, ConfigDict, StrictBool, ValidationError

from app.core.timezone import utc_now

from .config import Grant, Policy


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


async def authenticate(policy: Policy, http: httpx.AsyncClient, token: str) -> Principal | None:
    if not token or len(token) > 8192 or not token.isascii() or any(ch.isspace() for ch in token):
        return None
    if token.startswith("los_"):
        digest = hashlib.sha256(token.encode()).hexdigest()
        for grant in policy.grants:
            if (
                grant.key_sha256
                and secrets.compare_digest(digest, grant.key_sha256)
                and grant.expires_at
                and grant.expires_at > utc_now()
            ):
                return Principal(grant, grant.scopes)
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
    except ValidationError:
        return None
    audiences = [claims.aud] if isinstance(claims.aud, str) else claims.aud
    now = utc_now()
    if (
        not claims.active
        or claims.iss != provider.issuer
        or policy.resource not in audiences
        or claims.exp <= now.timestamp()
        or (claims.nbf is not None and claims.nbf > now.timestamp())
        or claims.token_type.lower() != "bearer"
        or claims.token_use not in ("access", "access_token")
    ):
        return None
    for grant in policy.grants:
        if (
            grant.subject == claims.sub
            and grant.client_id == claims.client_id
            and (grant.expires_at is None or grant.expires_at > now)
        ):
            return Principal(grant, grant.scopes.intersection(claims.scope.split()))
    return None
