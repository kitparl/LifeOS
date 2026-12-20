from datetime import timedelta
from unittest.mock import AsyncMock

import httpx
import pytest
from app.core.timezone import utc_now
from app.modules.integrations.mcp.auth import authenticate
from app.modules.integrations.mcp.config import Grant, OAuth, Policy
from app.modules.integrations.mcp.server import METADATA, Endpoint
from fastapi import FastAPI
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import ValidationError

from .conftest import KEY, ORIGIN

HEADERS = {"Authorization": f"Bearer {KEY}", "Accept": "application/json, text/event-stream"}
ISSUER = "https://issuer.example.org"
RPC = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}


def transport(endpoint):
    app = FastAPI()
    endpoint.install(app)
    return httpx.AsyncClient(base_url=ORIGIN, transport=httpx.ASGITransport(app=app))


async def test_sdk_session(endpoint):
    async with endpoint.run(), transport(endpoint) as http:
        http.headers.update(HEADERS)
        async with (
            streamable_http_client(ORIGIN + "/mcp", http_client=http) as (read, write, session_id),
            ClientSession(read, write) as session,
        ):
            init = await session.initialize()
            assert init.serverInfo.name == "LifeOS" and session_id() is None
            tools = {t.name: t for t in (await session.list_tools()).tools}
            assert tools["lifeos_list_tasks"].annotations.readOnlyHint
            assert "lifeos_cancel_event" not in tools
            result = await session.call_tool("lifeos_create_task", {"title": "First", "idempotency_key": "create_001"})
            assert not result.isError, result
            tasks = await session.call_tool("lifeos_list_tasks", {})
            assert tasks.structuredContent["items"][0]["id"] == result.structuredContent["id"]
            assert (await session.call_tool("lifeos_get_task", {"user_id": "bob"})).isError
            assert (await session.call_tool("lifeos_unknown", {})).isError
    assert endpoint.manager is endpoint.http is None


async def test_boundaries_and_limit(endpoint, caplog):
    async with endpoint.run(), transport(endpoint) as http:
        assert (await http.post("/mcp")).status_code == 401
        assert (await http.post("/mcp", headers={"Authorization": "Bearer los_bad"})).status_code == 401
        assert (await http.post("http://lifeos.example.org/mcp", headers=HEADERS)).status_code == 403
        for headers in ({"origin": "https://untrusted.example"}, {"host": "elsewhere"}):
            assert (await http.post("/mcp", headers={**HEADERS, **headers})).status_code == 403
        assert (await http.get("/mcp?token=bad", headers=HEADERS)).status_code == 403
        assert (await http.post("/mcp", headers=HEADERS, content=b"x" * 65537)).status_code == 413
        assert (await http.get("/mcp", headers=HEADERS)).status_code == 405
        assert (await http.get("/mcp/ready", headers=HEADERS)).status_code == 200
        assert (await http.post("/mcp", headers=HEADERS, json=RPC)).status_code == 200
        for _ in range(60):
            response = await http.get("/mcp/ready", headers=HEADERS)
        assert response.status_code == 429
        assert KEY not in caplog.text


def oauth_policy():
    return Policy(
        origin=ORIGIN,
        domains=["tasks"],
        writes=True,
        oauth=OAuth(issuer=ISSUER, introspection_url=ISSUER + "/check", client_id="resource", client_secret="fixture"),
        grants=[Grant(client_id="connector", subject="user", user_id="alice", scopes=["tasks:read"])],
    )


def claims():
    return dict(
        active=True,
        iss=ISSUER,
        sub="user",
        client_id="connector",
        scope="tasks:read tasks:write",
        aud=[ORIGIN + "/mcp"],
        exp=int(utc_now().timestamp()) + 300,
        token_type="Bearer",
    )


async def test_oauth_challenge_grants_and_revocation(endpoint, monkeypatch):
    endpoint = Endpoint(oauth_policy(), endpoint.registry, endpoint.factory)
    async with endpoint.run(), transport(endpoint) as http:
        response = await http.post("/mcp")
        assert response.status_code == 401 and ORIGIN + METADATA + "/mcp" in response.headers["WWW-Authenticate"]
        for path in (METADATA, METADATA + "/mcp"):
            meta = (await http.get(path)).json()
            assert meta["authorization_servers"] == [ISSUER] and meta["resource"] == ORIGIN + "/mcp"
        http.headers.update({**HEADERS, "Authorization": "Bearer oauth-token"})
        data = claims()

        async def introspect(url, auth, data):
            assert url == ISSUER + "/check" and auth[0] == "resource" and data["token"] == "oauth-token"
            return httpx.Response(200, json=reply, request=httpx.Request("POST", url))

        reply = data
        monkeypatch.setattr(endpoint.http, "post", introspect)
        tools = (await http.post("/mcp", json=RPC)).json()["result"]["tools"]
        assert {t["name"] for t in tools} == {
            "lifeos_list_tasks",
            "lifeos_get_task",
            "lifeos_search_tasks",
            "lifeos_get_task_summary",
        }
        for name in ("lifeos_create_task", "lifeos_list_memory"):
            body = {**RPC, "method": "tools/call", "params": {"name": name, "arguments": {}}}
            assert (await http.post("/mcp", json=body)).json()["result"]["isError"]
        reply = {"active": False}
        assert (await http.post("/mcp", json=RPC)).status_code == 401
        monkeypatch.setattr(endpoint.http, "post", AsyncMock(side_effect=httpx.ReadTimeout("timeout")))
        assert (await http.post("/mcp", json=RPC)).status_code == 503


@pytest.mark.parametrize(
    "bad",
    [
        {"iss": "wrong"},
        {"aud": "https://elsewhere"},
        {"sub": "bob"},
        {"client_id": "another"},
        {"exp": 0},
        {"nbf": 9999999999},
        {"active": "true"},
        {"token_type": "refresh_token"},
        {"token_use": "id"},
    ],
)
async def test_reject_oauth_claims(bad):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={**claims(), **bad}))
    ) as http:
        assert await authenticate(oauth_policy(), http, "token") is None


async def test_expired_or_removed_key(endpoint):
    grant = endpoint.policy.grants[0].model_copy(update={"expires_at": utc_now() - timedelta(seconds=1)})
    async with httpx.AsyncClient() as http:
        assert await authenticate(endpoint.policy.model_copy(update={"grants": (grant,)}), http, KEY) is None
        assert await authenticate(oauth_policy(), http, KEY) is None


def test_config_fails_closed():
    with pytest.raises(ValidationError):
        Policy(origin="http://insecure", grants=oauth_policy().grants, domains=["tasks"])
    with pytest.raises(ValidationError):
        Grant(user_id="a", client_id="a", key_sha256="1" * 64)
    with pytest.raises(ValidationError):
        Policy(origin=ORIGIN, oauth=oauth_policy().oauth, grants=oauth_policy().grants * 2, domains=["tasks"])


@pytest.mark.parametrize("test_database_url", ["file"], indirect=True)
async def test_simultaneous_grants_do_not_share_identity_or_discovery(endpoint):
    import asyncio
    import hashlib

    second = "los_second-client-only"
    grant = Grant(
        user_id="bob",
        client_id="second",
        key_sha256=hashlib.sha256(second.encode()).hexdigest(),
        expires_at=utc_now() + timedelta(hours=1),
        scopes=["tasks:read"],
    )
    config = endpoint.policy.model_copy(update={"grants": (*endpoint.policy.grants, grant)})
    service = Endpoint(config, endpoint.registry, endpoint.factory)
    async with service.run(), transport(service) as http:

        async def invoke(token, rpc):
            headers = {**HEADERS, "Authorization": "Bearer " + token}
            reply = await http.post("/mcp", headers=headers, json=rpc)
            return reply.json()["result"]

        create = {
            **RPC,
            "method": "tools/call",
            "params": {
                "name": "lifeos_create_task",
                "arguments": {"title": "Only Alice", "idempotency_key": "test-mixed"},
            },
        }
        assert not (await invoke(KEY, create))["isError"]
        denied, discovery = await asyncio.gather(invoke(second, create), invoke(KEY, RPC))
        assert denied["isError"] and any(t["name"] == "lifeos_create_task" for t in discovery["tools"])
        listing = {**RPC, "method": "tools/call", "params": {"name": "lifeos_list_tasks", "arguments": {}}}
        first, other = await asyncio.gather(invoke(KEY, listing), invoke(second, listing))
        assert first["structuredContent"]["total"] == 1 and other["structuredContent"]["total"] == 0
        assert "Only Alice" not in str(other)


async def test_http_body_limit_on_chunked_post(endpoint):
    async def parts():
        for _ in range(5):
            yield b"x" * 15000

    async with endpoint.run(), transport(endpoint) as http:
        assert (
            await http.post("/mcp", headers={**HEADERS, "Content-Type": "application/json"}, content=parts())
        ).status_code == 413
