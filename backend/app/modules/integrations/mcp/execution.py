"""One transaction per call, including idempotency, audit and the existing outbox."""

import asyncio
import hashlib
import json
import logging
from datetime import datetime, timedelta
from time import monotonic

from fastapi import status
from mcp.types import CallToolResult, TextContent
from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.crypto import decrypt, encrypt
from app.core.database import new_id
from app.core.exceptions import AppError, ConflictError, ForbiddenError, PayloadTooLargeError
from app.core.timezone import as_utc, safe_zone, utc_now
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository

from .auth import Principal
from .config import Policy
from .models import Audit, Receipt
from .registry import Capability, Context, Registry, Write

logger = logging.getLogger(__name__)
ERRORS = {
    status.HTTP_413_CONTENT_TOO_LARGE: "result_too_large_reduce_limit",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_403_FORBIDDEN: "forbidden",
    status.HTTP_409_CONFLICT: "conflict_refresh_before_retry",
    status.HTTP_502_BAD_GATEWAY: "sync_failed_reconcile_before_retry",
}


class Candidates(Exception):
    """Only pass previously authorized LifeOS entity IDs."""

    def __init__(self, ids: list[str]):
        self.ids = ids[:5]


def digest(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def timestamps(value):
    """SQLite returns naive UTC. Normalize nested service DTOs before JSON serialization."""
    if isinstance(value, datetime):
        return as_utc(value)
    if isinstance(value, list):
        return [timestamps(v) for v in value]
    if isinstance(value, dict):
        return {key: timestamps(v) for key, v in value.items()}
    return value


async def reserve(db: AsyncSession, actor: Principal, name: str, args: Write) -> tuple[Receipt, bool]:
    grant = actor.grant
    key = digest(grant.user_id, grant.client_id, grant.subject, name, args.idempotency_key)
    fingerprint = digest(args.model_dump(mode="json", exclude_unset=True))
    row = Receipt(key_hash=key, fingerprint=fingerprint)
    db.add(row)
    try:
        # First write acquires SQLite's writer lock. A competing insert waits for
        # commit or rollback, including across independent processes.
        await db.flush()
    except IntegrityError:
        await db.rollback()
        saved = await db.get(Receipt, key)
        if saved is None or saved.fingerprint != fingerprint:
            raise ConflictError("Idempotency conflict") from None
        return saved, True
    # Serialize duplicate checks across different keys for this owner on Postgres.
    await db.execute(select(User.id).where(User.id == grant.user_id).with_for_update())
    return row, False


async def purge_audit(factory: async_sessionmaker[AsyncSession], days: int) -> None:
    async with factory.begin() as db:
        await db.execute(delete(Audit).where(Audit.created_at < utc_now() - timedelta(days=days)))


class Executor:
    def __init__(self, registry: Registry, policy: Policy, factory: async_sessionmaker[AsyncSession]):
        self.registry, self.policy, self.factory = registry, policy, factory

    async def call(self, actor: Principal, name: str, arguments: dict) -> CallToolResult:
        cap = self.registry.tools.get(name)
        started = monotonic()
        audit = Audit(
            id=new_id(),
            user_id=actor.grant.user_id,
            client=digest(actor.grant.client_id)[:16],
            tool=name if cap else "unknown",
            operation="write" if cap and cap.writes else "read",
        )
        details = {}
        outcome = "internal_error"
        try:
            allowed = self.registry.allowed(self.policy, actor)
            if not cap or name not in allowed:
                raise ForbiddenError()
            result = await asyncio.wait_for(self._execute(cap, actor, allowed, arguments, audit, started), timeout=15)
            outcome = audit.outcome
            return CallToolResult(content=[TextContent(type="text", text=result)], structuredContent=json.loads(result))
        except Candidates as exc:
            outcome = "possible_duplicate"
            details = {"candidate_ids": exc.ids}
        except ValidationError as exc:
            outcome = "invalid_arguments"
            details = {
                "fields": [
                    e["loc"][0] for e in exc.errors() if e["loc"] and cap and e["loc"][0] in cap.inputs.model_fields
                ][:5]
            }
        except AppError as exc:
            outcome = ERRORS.get(exc.status_code, "invalid_request")
        except asyncio.TimeoutError:
            outcome = "timeout_check_state"
        except Exception as exc:
            # SQL errors and SDK exceptions can contain bound parameters.
            logger.error("MCP call %s failed (%s)", audit.id, type(exc).__name__)
        finally:
            logger.info(
                json.dumps(
                    dict(
                        event="mcp_call",
                        correlation_id=audit.id,
                        user_id=audit.user_id,
                        client=audit.client,
                        operation=audit.operation,
                        tool=audit.tool,
                        outcome=outcome,
                        duration_ms=int((monotonic() - started) * 1000),
                    )
                )
            )
        error = json.dumps(dict(error=outcome, correlation_id=audit.id, **details))
        return CallToolResult(isError=True, content=[TextContent(type="text", text=error)])

    async def _execute(
        self, cap: Capability, actor: Principal, allowed: frozenset[str], arguments: dict, audit: Audit, started: float
    ) -> str:
        args = cap.inputs.model_validate_json(json.dumps(arguments))
        async with self.factory() as db:
            receipt, replay = None, False
            if isinstance(args, Write):
                receipt, replay = await reserve(db, actor, cap.tool.name, args)
            zone = await UserRepository(db).get_timezone(actor.grant.user_id)
            if not zone:
                raise ForbiddenError()
            ctx = Context(db, actor, safe_zone(zone), allowed)
            if replay and receipt and isinstance(args, Write):
                await args.authorize_replay(ctx)
                data = cap.output.model_validate_json(decrypt(receipt.result))
            else:
                data = await cap.handler(ctx, args)
            if type(data) is not cap.output:
                raise TypeError("Tool output does not match manifest")
            result = cap.output.model_validate(timestamps(data.model_dump())).model_dump_json()
            if len(result.encode()) > 65536:
                raise PayloadTooLargeError()
            if receipt and not replay:
                receipt.result = encrypt(result)
            audit.outcome = "replayed" if replay else "ok"
            audit.entity_id = getattr(data, "id", None)
            audit.duration_ms = int((monotonic() - started) * 1000)
            db.add(audit)
            await db.commit()
            return result
