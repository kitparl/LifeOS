"""Explicit manifest. Both discovery and invocation use the same policy."""

from __future__ import annotations

import inspect
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Literal, get_type_hints
from zoneinfo import ZoneInfo

from mcp.types import Tool, ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timezone import utc_now

from .auth import Principal
from .config import Policy


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class Write(Input):
    async def authorize_replay(self, ctx: Context, saved: BaseModel) -> None:
        """Recheck that a saved result may still be returned, such as shared access or the local day."""

    idempotency_key: str = Field(
        min_length=8,
        max_length=128,
        pattern=r"^[a-zA-Z0-9._:-]+$",
        description="Fresh random ID, such as a UUID, for every new operation. Reuse it only to retry that operation.",
    )


class NamedWrite(Write):
    distinct_from: list[Annotated[str, Field(min_length=1, max_length=36)]] = Field(
        default_factory=list,
        max_length=5,
        description="Reviewed same-name candidate IDs that are separate records.",
    )


class WriteResult(BaseModel):
    id: str
    replayed: bool = Field(
        default=False,
        description="True if an earlier call with this key did the work. Nothing was done now and the record may have changed.",
    )


class WholeText(BaseModel):
    """A result whose text must never be shortened, such as a document that is edited and saved back."""


class Page(Input):
    limit: int = Field(default=10, ge=1, le=30, strict=True)
    offset: int = Field(default=0, ge=0, le=10000, strict=True)


class Brief(Input):
    max_text: int | None = Field(
        default=None,
        ge=100,
        le=8000,
        strict=True,
        description="Shorten every text to this many characters, for a cheap overview.",
    )


@dataclass(frozen=True)
class Context:
    db: AsyncSession
    principal: Principal
    zone: ZoneInfo
    allowed: frozenset[str]

    @property
    def user_id(self) -> str:
        return self.principal.grant.user_id


Risk = Literal["read", "write", "sensitive_read", "sensitive_write", "destructive"]
Handler = Callable[..., Awaitable[BaseModel]]


@dataclass(frozen=True)
class Capability:
    tool: Tool
    domain: str
    scopes: frozenset[str]
    risk: Risk
    inputs: type[Input]
    output: type[BaseModel]
    handler: Handler

    @property
    def writes(self) -> bool:
        return issubclass(self.inputs, Write)

    def enabled(self, policy: Policy) -> bool:
        return (
            self.domain in policy.domains
            and self.tool.name not in policy.disabled_tools
            and all(s.split(":")[0] in policy.domains for s in self.scopes)
            and (not self.writes or policy.writes)
            and (self.risk in {"read", "write"} or self.tool.name in policy.sensitive_tools)
        )

    def permits(self, policy: Policy, actor: Principal) -> bool:
        return (
            self.enabled(policy)
            and self.scopes <= actor.scopes
            and (
                self.risk != "destructive"
                or (actor.grant.cancellation is not None and actor.grant.cancellation.expires_at > utc_now())
            )
        )


class Registry:
    def __init__(self) -> None:
        self.tools: dict[str, Capability] = {}

    def register(
        self, handler: Handler, domain: str, risk: Risk, *scopes: str, external: bool = False, replaces: bool = False
    ) -> None:
        name = f"lifeos_{handler.__name__}"
        description = inspect.getdoc(handler)
        hints = get_type_hints(handler)
        inputs, output = hints.get("args"), hints.get("return")
        if (
            name in self.tools
            or not re.fullmatch(r"lifeos_[a-z0-9_]{1,57}", name)
            or not description
            or not domain
            or not scopes
            or not inspect.iscoroutinefunction(handler)
            or not isinstance(inputs, type)
            or not issubclass(inputs, Input)
            or not isinstance(output, type)
            or not issubclass(output, BaseModel)
            or risk not in ("read", "write", "sensitive_read", "sensitive_write", "destructive")
            or any(not re.fullmatch(r"[a-z_]+:(read|write|google_write|cancel)", s) for s in scopes)
        ):
            raise ValueError(f"Invalid or duplicate capability {name}")
        writes = issubclass(inputs, Write)
        if (
            writes != (risk in ("write", "sensitive_write", "destructive"))
            or (writes and not issubclass(output, WriteResult))
            or writes != any(not s.endswith(":read") for s in scopes)
            or f"{domain}:read" not in scopes
            or (writes and f"{domain}:{'cancel' if risk == 'destructive' else 'write'}" not in scopes)
        ):
            raise ValueError(f"Inconsistent write policy for {name}")
        tool = Tool(
            name=name,
            description=description,
            inputSchema=inputs.model_json_schema(),
            outputSchema=output.model_json_schema(mode="serialization"),
            annotations=ToolAnnotations(
                readOnlyHint=not writes,
                destructiveHint=replaces or risk == "destructive",
                idempotentHint=True,
                openWorldHint=external,
            ),
        )
        self.tools[name] = Capability(tool, domain, frozenset(scopes), risk, inputs, output, handler)

    def allowed(self, policy: Policy, actor: Principal) -> frozenset[str]:
        return frozenset(name for name, cap in self.tools.items() if cap.permits(policy, actor))

    def grantable(self, policy: Policy) -> dict[str, frozenset[str]]:
        """Plain read and write scopes per domain that users may give their own keys."""
        scopes = set().union(*(cap.scopes for cap in self.tools.values() if cap.enabled(policy)))
        return {
            domain: frozenset(s for s in scopes if s in (f"{domain}:read", f"{domain}:write"))
            for domain in sorted({s.split(":")[0] for s in scopes})
        }

    def sensitive_domains(self, policy: Policy) -> frozenset[str]:
        """Domains to point out as private before a user ticks them."""
        return frozenset(
            cap.domain for cap in self.tools.values() if cap.risk.startswith("sensitive") and cap.enabled(policy)
        )

    def validate_policy(self, policy: Policy) -> None:
        if (
            (policy.disabled_tools | policy.sensitive_tools) - self.tools.keys()
            or policy.domains - {c.domain for c in self.tools.values()}
            or set().union(*(g.scopes for g in policy.grants)) - set().union(*(c.scopes for c in self.tools.values()))
        ):
            raise ValueError("Unknown MCP tool, domain or permission")
