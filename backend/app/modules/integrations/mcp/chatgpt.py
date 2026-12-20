"""Owner-managed confidential OAuth clients. Each registration is bound to one LifeOS resource."""

import base64
import hashlib
import logging
import re
import secrets
from datetime import timedelta
from urllib.parse import parse_qsl, urlencode

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, get_or_404
from app.core.timezone import as_utc, utc_now

from .config import Grant, Policy
from .keys import selected_scopes, to_info
from .models import ChatGPTClient
from .schemas import CALLBACK, ClientCreate, ClientCreated, ClientInfo, ConsentRequest, ConsentResult

logger = logging.getLogger(__name__)
ACCESS_PREFIX = "mcp_at_"
SCOPE = "lifeos"
OFFLINE = "offline_access"


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def parameters(raw: str) -> dict[str, str]:
    pairs = parse_qsl(raw, keep_blank_values=True, max_num_fields=24, errors="strict")
    if len(dict(pairs)) != len(pairs) or any("\x00" in value for _, value in pairs):
        raise ValueError("Invalid OAuth parameter")
    return dict(pairs)


def info(row: ChatGPTClient) -> ClientInfo:
    active = bool(row.refresh_hash or (row.access_expires_at and as_utc(row.access_expires_at) > utc_now()))
    return ClientInfo(**to_info(row).model_dump(), authorized=active and as_utc(row.expires_at) > utc_now())


class ChatGPTService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def clients(self, owner: str) -> list[ClientInfo]:
        query = select(ChatGPTClient).where(ChatGPTClient.user_id == owner).order_by(ChatGPTClient.created_at.desc())
        return [info(row) for row in await self.db.scalars(query)]

    async def register(
        self, owner: str, data: ClientCreate, resource: str, grantable: dict[str, frozenset[str]]
    ) -> ClientCreated:
        secret = secrets.token_urlsafe(32)
        row = ChatGPTClient(
            user_id=owner,
            name=data.name,
            resource=resource,
            redirect_uri=data.redirect_uri,
            secret_hash=digest(secret),
            scopes=" ".join(sorted(selected_scopes(data, grantable))),
            expires_at=utc_now() + timedelta(days=data.expires_in_days),
        )
        self.db.add(row)
        await self.db.flush()
        logger.info("MCP ChatGPT registered client=%s", row.id)
        return ClientCreated(**info(row).model_dump(), client_secret=secret)

    async def owned(self, owner: str, client_id: str) -> ChatGPTClient:
        query = select(ChatGPTClient).where(ChatGPTClient.user_id == owner, ChatGPTClient.id == client_id)
        return get_or_404(await self.db.scalar(query), "ChatGPT connection not found for this account")

    async def revoke(self, owner: str, client_id: str) -> None:
        row = await self.owned(owner, client_id)
        await self.db.delete(row)
        await self.db.flush()
        logger.info("MCP ChatGPT revoked client=%s", row.id)

    async def consent(self, owner: str, data: ConsentRequest, policy: Policy) -> ConsentResult:
        try:
            args = parameters(data.query)
        except ValueError:
            raise BadRequestError("Invalid OAuth parameters") from None
        scopes = set(args.get("scope", SCOPE).split())
        # Report field names only. Never echo OAuth request values into errors or logs.
        checks = {
            "response_type": args.get("response_type") == "code",
            "resource": args.get("resource") == policy.resource,
            "code_challenge_method": args.get("code_challenge_method") == "S256",
            "code_challenge": bool(re.fullmatch(r"[A-Za-z0-9_-]{43}", args.get("code_challenge", ""))),
            "state": bool(args.get("state")),
            "client_id": bool(args.get("client_id")),
            "scope": scopes in ({SCOPE}, {SCOPE, OFFLINE}),
        }
        rejected = [name for name, valid in checks.items() if not valid]
        if rejected:
            raise BadRequestError("Missing or invalid ChatGPT OAuth fields: " + ", ".join(rejected))
        row = await self.owned(owner, args["client_id"])
        # Registrations predating per-connector callbacks only allow the stable redirect.
        callback = row.redirect_uri or CALLBACK
        if args.get("redirect_uri") != callback:
            raise BadRequestError("Callback mismatch. Create a new LifeOS client with the exact ChatGPT redirect_uri.")
        if row.resource != policy.resource or as_utc(row.expires_at) <= utc_now():
            raise BadRequestError("Create a new ChatGPT connection in Integrations")
        result = ConsentResult(client=info(row), offline=OFFLINE in scopes)
        if data.decision == "review":
            return result
        params = {"state": args["state"], "iss": policy.origin}
        if data.decision == "allow":
            code = secrets.token_urlsafe(32)
            row.code_hash = digest(code)
            row.code_expires_at = utc_now() + timedelta(minutes=2)
            row.challenge = args["code_challenge"]
            row.code_offline = result.offline
            await self.db.flush()
            params["code"] = code
        else:
            params["error"] = "access_denied"
        logger.info("MCP ChatGPT consent client=%s decision=%s", row.id, data.decision)
        result.redirect = callback + "?" + urlencode(params)
        return result

    async def grant(self, token_hash: str, resource: str) -> Grant | None:
        now = utc_now()
        row = await self.db.scalar(
            select(ChatGPTClient).where(
                ChatGPTClient.access_hash == token_hash,
                ChatGPTClient.resource == resource,
                ChatGPTClient.access_expires_at > now,
                ChatGPTClient.expires_at > now,
            )
        )
        if not row:
            return None
        return Grant(
            client_id=f"chatgpt:{row.id}",
            subject=row.user_id,
            user_id=row.user_id,
            expires_at=as_utc(row.access_expires_at),
            scopes=row.scopes.split(),
        )

    async def exchange(self, args: dict[str, str], resource: str) -> dict:
        """Validate the client and consume the matching credential atomically, including on SQLite."""
        now = utc_now()
        client_id = args.get("client_id", "")
        if not re.fullmatch(r"[0-9a-f-]{36}", client_id):
            return {"error": "invalid_client"}
        row = await self.db.get(ChatGPTClient, client_id)
        secret = args.get("client_secret", "")
        if not row or not secret or not secrets.compare_digest(row.secret_hash, digest(secret)):
            return {"error": "invalid_client"}
        if row.resource != resource or args.get("resource") != resource:
            return {"error": "invalid_target"}
        lifetime = min(900, int((as_utc(row.expires_at) - now).total_seconds()))
        if lifetime < 1:
            return {"error": "invalid_grant"}
        change = update(ChatGPTClient).where(ChatGPTClient.id == row.id, ChatGPTClient.expires_at > now)
        if args.get("grant_type") == "authorization_code":
            verifier = args.get("code_verifier", "")
            if not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", verifier) or args.get("redirect_uri") != (
                row.redirect_uri or CALLBACK
            ):
                return {"error": "invalid_grant"}
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
            change = change.where(
                ChatGPTClient.code_hash == digest(args.get("code", "")),
                ChatGPTClient.code_expires_at > now,
                ChatGPTClient.challenge == challenge,
                ChatGPTClient.code_offline == row.code_offline,
            ).values(code_hash=None, challenge=None, code_expires_at=None, code_offline=False)
            offline = row.code_offline
        elif args.get("grant_type") == "refresh_token":
            if set(args.get("scope", SCOPE + " " + OFFLINE).split()) not in ({SCOPE}, {SCOPE, OFFLINE}):
                return {"error": "invalid_scope"}
            change = change.where(ChatGPTClient.refresh_hash == digest(args.get("refresh_token", "")))
            offline = True
        else:
            return {"error": "unsupported_grant_type"}

        access = ACCESS_PREFIX + secrets.token_urlsafe(32)
        refresh = secrets.token_urlsafe(32) if offline else None
        change = change.values(
            access_hash=digest(access),
            access_expires_at=now + timedelta(seconds=lifetime),
            refresh_hash=digest(refresh) if refresh else None,
        )
        result = await self.db.execute(change.execution_options(synchronize_session=False))
        if result.rowcount != 1:
            return {"error": "invalid_grant"}
        logger.info("MCP ChatGPT token client=%s grant=%s", row.id, args["grant_type"])
        tokens = dict(access_token=access, token_type="Bearer", expires_in=lifetime, scope=SCOPE)
        if refresh:
            tokens.update(refresh_token=refresh, scope=f"{SCOPE} {OFFLINE}")
        return tokens
