import ast
from pathlib import Path

import pytest
from app.modules.integrations.mcp.catalog import CATALOG, render
from app.modules.integrations.mcp.registry import Registry
from app.modules.integrations.mcp.tools import tasks
from jsonschema import Draft202012Validator


def test_catalog_and_schema_contract(registry):
    assert CATALOG.read_text(encoding="utf-8") == render(registry)
    for cap in registry.tools.values():
        assert cap.tool.annotations.readOnlyHint != cap.writes
        for schema in (cap.tool.inputSchema, cap.tool.outputSchema):
            Draft202012Validator.check_schema(schema)
        assert cap.tool.inputSchema["additionalProperties"] is False
        assert "user_id" not in cap.tool.inputSchema["properties"]
        assert ("idempotency_key" in cap.tool.inputSchema.get("required", [])) == cap.writes


def test_every_capability_has_a_positive_integration_case(registry):
    # Integration tests use the shared call fixture to check structured and text
    # responses against the published output schema. Negative-only cases do not count.
    exercised = set()
    for path in Path(__file__).parent.glob("test_*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "call"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and all(k.arg != "error" for k in node.keywords)
            ):
                exercised.add("lifeos_" + node.args[0].value)
    assert exercised == registry.tools.keys()


def test_reject_incomplete_registration():
    registry = Registry()
    registry.register(tasks.list_tasks, "tasks", "read", "tasks:read")

    async def missing(ctx, args):
        """An untyped handler."""

    for handler, risk, scopes in [
        (tasks.list_tasks, "read", ["tasks:read"]),
        (tasks.create_task, "read", ["tasks:read"]),
        (tasks.search_tasks, "missing", ["tasks:read"]),
        (tasks.search_tasks, "read", []),
        (missing, "read", ["tasks:read"]),
    ]:
        with pytest.raises(ValueError):
            registry.register(handler, "tasks", risk, *scopes)
