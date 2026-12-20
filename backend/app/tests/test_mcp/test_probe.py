import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import UUID

import httpx
from jsonschema import validate
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp_probe import MAX_MESSAGES, create_app

URL = "http://127.0.0.1:8765/mcp"


@asynccontextmanager
async def transport():
    app = create_app()
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as http,
    ):
        yield http


@asynccontextmanager
async def connect():
    async with (
        transport() as http,
        streamable_http_client(URL, http_client=http) as (read, write, session_id),
        ClientSession(read, write) as session,
    ):
        init = await session.initialize()
        assert init.serverInfo.name == "LifeOS Probe" and session_id() is None
        yield session


async def test_probe_execution_and_restart(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("MCP_PROBE_DIR", str(tmp_path))
    caplog.set_level(logging.INFO, logger="uvicorn.error.mcp_probe")
    async with connect() as session:
        tools = {tool.name: tool for tool in (await session.list_tools()).tools}
        assert set(tools) == {"ping", "get_test_data", "save_test_message", "get_test_messages"}
        for name, tool in tools.items():
            assert tool.meta["securitySchemes"] == [{"type": "noauth"}]
            assert tool.inputSchema["additionalProperties"] is False
            assert tool.annotations.readOnlyHint == tool.annotations.idempotentHint == (name != "save_test_message")
            assert tool.annotations.destructiveHint is False and tool.annotations.openWorldHint is False

        async def run(name, **args):
            response = await session.call_tool(name, args)
            data = response.structuredContent
            assert not response.isError and data == json.loads(response.content[0].text)
            validate(data, tools[name].outputSchema)
            assert UUID(data["request_id"]).version == 4
            assert datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00")).tzinfo == timezone.utc
            assert f"tool={name} request_id={data['request_id']} outcome=ok" in caplog.text
            return data

        first = await run("ping")
        assert first["message"] == "Ping successful"
        assert first["request_id"] != (await run("ping"))["request_id"]
        sample = await run("get_test_data")
        assert sample["active"] is True and sample["items"] == [2, 3, 5]
        assert not (await run("get_test_messages"))["messages"]
        saved = await run("save_test_message", message="sample-marker-1")
        assert (await run("get_test_messages"))["messages"] == [saved]
        assert "sample-marker-1" not in caplog.text

    async with connect() as restarted:
        result = await restarted.call_tool("get_test_messages", {})
        assert result.structuredContent["messages"] == [saved]


async def test_probe_validation_and_capacity(tmp_path, monkeypatch):
    monkeypatch.setenv("MCP_PROBE_DIR", str(tmp_path))
    async with connect() as session:
        for args in [{}, {"message": "ok", "extra": 1}, *({"message": m} for m in [1, " ", "a\nb", "x" * 161])]:
            result = await session.call_tool("save_test_message", args)
            assert result.isError and json.loads(result.content[0].text)["error"] == "invalid_arguments"
        assert (await session.call_tool("ping", {"unexpected": 1})).isError
        assert (await session.call_tool("lifeos_list_tasks", {})).isError
        assert not list(tmp_path.iterdir())
        for _ in range(MAX_MESSAGES):
            assert not (await session.call_tool("save_test_message", {"message": "x" * 160})).isError
        full = await session.call_tool("save_test_message", {"message": "last"})
        assert full.isError and json.loads(full.content[0].text)["error"] == "storage_full"
        assert len((await session.call_tool("get_test_messages", {})).structuredContent["messages"]) == MAX_MESSAGES


async def test_probe_http_boundary(tmp_path, monkeypatch):
    monkeypatch.setenv("MCP_PROBE_DIR", str(tmp_path))
    async with transport() as http:
        assert (await http.get(URL)).status_code == 405
        assert (await http.get(URL + "/ready")).status_code == 404
        assert (await http.post(URL + "?token=x")).status_code == 403
        for key in ("Origin", "Authorization", "Cookie"):
            assert (await http.post(URL, headers={key: "untrusted"}, json={})).status_code == 403
        assert (await http.post(URL, headers={"Host": "foreign"}, json={})).status_code == 421
        assert (await http.post(URL, content=b"x" * 8193)).status_code == 413
        for _ in range(90):
            response = await http.post(URL, headers={"Authorization": "invalid"})
        assert response.status_code == 429 and response.headers["Retry-After"] == "60"


async def test_failed_save_does_not_publish_message(tmp_path, monkeypatch):
    monkeypatch.setenv("MCP_PROBE_DIR", str(tmp_path))
    async with connect() as session:
        (tmp_path / "probe-messages.tmp").mkdir()
        result = await session.call_tool("save_test_message", {"message": "discard-me"})
        assert result.isError and json.loads(result.content[0].text)["error"] == "storage_unavailable"
        assert not (await session.call_tool("get_test_messages", {})).structuredContent["messages"]
