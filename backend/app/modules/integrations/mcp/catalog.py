"""Generate the checked-in capability table directly from the SDK tool definitions."""

import hashlib
import json
from pathlib import Path

from .registry import Registry
from .tools import build_registry

CATALOG = Path(__file__).resolve().parents[5] / "docs/mcp/catalog.md"


def render(registry: Registry) -> str:
    lines = [
        "# LifeOS MCP tool catalog",
        "",
        "Generated with `python -m app.modules.integrations.mcp.catalog` from backend. Review all contract changes.",
        "The [integration guide](README.md) defines visibility, exclusions and the extension checklist.",
        "Every row requires its domain and every listed scope. Sensitive and destructive tools require individual opt-in.",
        "All tools have idempotentHint=true. Every write requires an idempotency key. Read risks have readOnlyHint=true.",
        "External and destructive columns show openWorldHint and destructiveHint. The digest covers both JSON schemas.",
        "Use authenticated tools/list to retrieve the complete deployed schemas for your grants.",
        "",
        "| Tool | Domain | Required scopes | Risk | External | Destructive | Schema SHA-256 prefix | Usage |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, cap in sorted(registry.tools.items()):
        tool = cap.tool
        schemas = json.dumps([tool.inputSchema, tool.outputSchema], sort_keys=True)
        digest = hashlib.sha256(schemas.encode()).hexdigest()[:16]
        scopes = " ".join(f"`{s}`" for s in sorted(cap.scopes))
        external = "yes" if tool.annotations.openWorldHint else "no"
        destructive = "yes" if tool.annotations.destructiveHint else "no"
        lines.append(
            f"| `{name}` | {cap.domain} | {scopes} | {cap.risk} | {external} | {destructive} | `{digest}` | {tool.description} |"
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    CATALOG.write_text(render(build_registry()), encoding="utf-8")
