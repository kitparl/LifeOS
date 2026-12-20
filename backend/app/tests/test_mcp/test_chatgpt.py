import asyncio
import base64
import hashlib
from contextlib import asynccontextmanager
from datetime import timedelta
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from app.core.timezone import utc_now
from app.modules.integrations.mcp.models import ChatGPTClient
from app.modules.integrations.mcp.oauth import DISCOVERY, TOKEN
from app.modules.integrations.mcp.schemas import CALLBACK
from app.modules.integrations.mcp.server import METADATA
from fastapi import FastAPI
from mcp import ClientSession
from mcp.client.auth import OAuthClientProvider
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.auth import OAuthClientInformationFull, OAuthClientMetadata
from sqlalchemy import select, update

from .conftest import ORIGIN
from .test_transport import RPC
from .test_user_keys import API, bearer, create, sign_up, tool_call

URL = API + "/chatgpt"
RESOURCE = ORIGIN + "/mcp"
VERIFIER = "A" * 64
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")


@asynccontextmanager
async def linked(client, mcp):
    app = FastAPI()
    mcp.install(app, chatgpt=True)
    owner = await sign_up(client, "gpt_owner")
    response = await client.post(URL, headers=owner, json={"name": "Plus", "domains": ["tasks"], "write": True})
    assert response.status_code == 201 and response.headers["cache-control"] == "no-store"
    registration = response.json()
    async with mcp.run(), httpx.AsyncClient(base_url=ORIGIN, transport=httpx.ASGITransport(app=app)) as http:
        yield http, owner, registration


def query(registration, **changes):
    args = dict(
        client_id=registration["id"],
        redirect_uri=CALLBACK,
        resource=RESOURCE,
        state="opaque+state",
        response_type="code",
        code_challenge_method="S256",
        code_challenge=CHALLENGE,
        scope="lifeos offline_access",
    )
    return urlencode({**args, **changes})


async def consent(client, headers, args, decision="allow"):
    return await client.post(URL + "/consent", headers=headers, json=dict(query=args, decision=decision))


async def authorize(client, owner, registration, **changes):
    approved = await consent(client, owner, query(registration, **changes))
    assert approved.status_code == 200 and approved.headers["cache-control"] == "no-store"
    redirect = approved.json()["redirect"]
    assert redirect.startswith(CALLBACK + "?")
    args = parse_qs(urlsplit(redirect).query)
    assert args["state"] == ["opaque+state"] and args["iss"] == [ORIGIN]
    return dict(
        grant_type="authorization_code",
        client_id=registration["id"],
        client_secret=registration["client_secret"],
        redirect_uri=CALLBACK,
        resource=RESOURCE,
        code=args["code"][0],
        code_verifier=VERIFIER,
    )


async def test_discovery_consent_execution_rotation_and_revocation(client, mcp, caplog):
    async with linked(client, mcp) as (http, owner, registration):
        assert registration["authorized"] is False
        assert registration["client_secret"] not in (await client.get(URL, headers=owner)).text
        assert (await client.get(API, headers=owner)).json()["keys"] == []
        missing = await http.post("/mcp")
        assert missing.status_code == 401 and ORIGIN + METADATA + "/mcp" in missing.headers["www-authenticate"]
        for path in (METADATA, METADATA + "/mcp"):
            meta = (await http.get(path)).json()
            assert meta["resource"] == RESOURCE and meta["authorization_servers"] == [ORIGIN]
            assert meta["scopes_supported"] == ["lifeos"]
        discovery = (await http.get(DISCOVERY)).json()
        assert discovery["authorization_endpoint"] == ORIGIN + "/connect/chatgpt"
        assert discovery["issuer"] == ORIGIN and discovery["authorization_response_iss_parameter_supported"]
        assert discovery["code_challenge_methods_supported"] == ["S256"]
        assert discovery["token_endpoint"] == ORIGIN + TOKEN
        review = (await consent(client, owner, query(registration), "review")).json()
        assert review["client"]["domains"] == ["tasks"] and review["offline"] and review["redirect"] is None
        denied = await consent(client, owner, query(registration), "deny")
        assert "error=access_denied" in denied.json()["redirect"]
        async with client.session_factory() as db:
            assert (await db.scalar(select(ChatGPTClient))).code_hash is None

        form = await authorize(client, owner, registration)
        exchanges = await asyncio.gather(*(http.post(TOKEN, data=form) for _ in range(2)))
        assert sorted(r.status_code for r in exchanges) == [200, 400]
        response = next(r for r in exchanges if r.status_code == 200)
        assert response.headers["cache-control"] == "no-store"
        tokens = response.json()
        assert tokens["expires_in"] == 900
        headers = bearer(tokens["access_token"])
        listing = (await http.post("/mcp", headers=headers, json=RPC)).json()["result"]["tools"]
        assert all(t["_meta"]["securitySchemes"] == [{"type": "oauth2", "scopes": ["lifeos"]}] for t in listing)
        names = {t["name"] for t in listing}
        assert "lifeos_create_task" in names and "lifeos_list_events" not in names
        task = tool_call("create_task", title="From ChatGPT", idempotency_key="chatgpt-test-01")
        result = (await http.post("/mcp", headers=headers, json=task)).json()["result"]
        assert not result["isError"]
        tasks = (await http.post("/mcp", headers=headers, json=tool_call("list_tasks"))).json()["result"]
        assert tasks["structuredContent"]["items"][0]["id"] == result["structuredContent"]["id"]
        assert (await client.get(URL, headers=owner)).json()["clients"][0]["authorized"]
        assert (await http.post("/mcp", headers=bearer(tokens["refresh_token"]), json=RPC)).status_code == 401
        refresh = dict(grant_type="refresh_token", refresh_token=tokens["refresh_token"], resource=RESOURCE)
        auth = (registration["id"], registration["client_secret"])
        assert (await http.post(TOKEN, data={**refresh, "scope": "admin"}, auth=auth)).status_code == 400
        rotated = (await http.post(TOKEN, data=refresh, auth=auth)).json()
        assert rotated["refresh_token"] != tokens["refresh_token"]
        assert (await http.post(TOKEN, data=refresh, auth=auth)).status_code == 400
        assert (await http.post("/mcp", headers=headers, json=RPC)).status_code == 401
        current = bearer(rotated["access_token"])
        assert (await http.post("/mcp", headers=current, json=RPC)).status_code == 200

        key = await create(client, owner)
        claude = bearer(key["key"])
        tools = (await http.post("/mcp", headers=claude, json=RPC)).json()["result"]["tools"]
        assert all("_meta" not in tool for tool in tools)
        assert (await client.delete(URL + "/" + registration["id"], headers=owner)).status_code == 204
        assert (await http.post("/mcp", headers=current, json=RPC)).status_code == 401
        assert (
            await http.post(TOKEN, data={**refresh, "refresh_token": rotated["refresh_token"]}, auth=auth)
        ).status_code == 401
        assert (await http.post("/mcp", headers=claude, json=RPC)).status_code == 200
        for secret in (tokens["access_token"], tokens["refresh_token"], form["code"], registration["client_secret"]):
            assert secret not in caplog.text


async def test_consent_and_token_boundaries(client, mcp):
    async with linked(client, mcp) as (http, owner, registration):
        other = await sign_up(client, "gpt_other")
        assert (await client.get(URL, headers=other)).json()["clients"] == []
        assert (await client.delete(URL + "/" + registration["id"], headers=other)).status_code == 404
        assert (await consent(client, other, query(registration))).status_code == 404
        assert (await consent(client, {}, query(registration))).status_code == 401
        for change in [
            dict(resource=ORIGIN),
            dict(scope="admin"),
            dict(code_challenge_method="plain"),
            dict(code_challenge="bad"),
            dict(state=""),
        ]:
            response = await consent(client, owner, query(registration, **change))
            assert response.status_code == 400
            assert response.json()["detail"] == "Missing or invalid ChatGPT OAuth fields: " + next(iter(change))
        assert (await consent(client, owner, query(registration) + "&scope=lifeos")).status_code == 400
        form = await authorize(client, owner, registration, scope="lifeos")
        for field in ("code_verifier", "client_secret", "code", "resource", "redirect_uri", "client_id"):
            response = await http.post(TOKEN, data={**form, field: "x" * 64})
            assert response.status_code in (400, 401) and "access_token" not in response.text
        assert (await http.post(TOKEN, json=form)).status_code == 400
        assert (await http.post(TOKEN, data={"code": "x" * 17000})).status_code == 413
        tokens = (await http.post(TOKEN, data=form)).json()
        assert "refresh_token" not in tokens and tokens["scope"] == "lifeos"
        form = await authorize(client, owner, registration)
        async with client.session_factory.begin() as db:
            await db.execute(
                update(ChatGPTClient).values(
                    code_expires_at=utc_now() - timedelta(minutes=1), access_expires_at=utc_now() - timedelta(minutes=1)
                )
            )
        assert (await http.post(TOKEN, data=form)).status_code == 400
        assert (await http.post("/mcp", headers=bearer(tokens["access_token"]), json=RPC)).status_code == 401


async def test_disabled_by_default(client, mcp):
    app = FastAPI()
    mcp.install(app)
    owner = await sign_up(client, "gpt_off")
    assert not (await client.get(URL, headers=owner)).json()["enabled"]
    assert (await client.post(URL, headers=owner, json={"name": "GPT", "domains": ["tasks"]})).status_code == 409
    async with httpx.AsyncClient(base_url=ORIGIN, transport=httpx.ASGITransport(app=app)) as http:
        assert (await http.get(DISCOVERY)).status_code == 404
        assert (await http.post(TOKEN)).status_code == 404


async def test_sdk_oauth_discovery_and_read_only_tools(client, mcp):
    """The SDK performs the challenge, discovery, PKCE, exchange and actual MCP calls."""
    async with linked(client, mcp) as (http, owner, _):
        registration = (await client.post(URL, headers=owner, json={"name": "Free", "domains": ["tasks"]})).json()
        storage = AsyncMock()
        storage.get_tokens.return_value = None
        metadata = OAuthClientMetadata(redirect_uris=[CALLBACK], token_endpoint_auth_method="client_secret_post")
        storage.get_client_info.return_value = OAuthClientInformationFull(
            **metadata.model_dump(),
            client_id=registration["id"],
            client_secret=registration["client_secret"],
        )
        callback = {}

        async def redirect(url):
            assert url.startswith(ORIGIN + "/connect/chatgpt?")
            response = await consent(client, owner, urlsplit(url).query)
            assert response.status_code == 200
            callback.update(parse_qs(urlsplit(response.json()["redirect"]).query))

        async def receive():
            return callback["code"][0], callback["state"][0]

        http.auth = OAuthClientProvider(RESOURCE, metadata, storage, redirect, receive)
        async with (
            streamable_http_client(RESOURCE, http_client=http) as (read, write, _),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            tools = (await session.list_tools()).tools
            assert all(t.annotations.readOnlyHint for t in tools)
            assert (await session.call_tool("lifeos_list_tasks", {})).structuredContent["total"] == 0
            denied = await session.call_tool(
                "lifeos_create_task", {"title": "Denied", "idempotency_key": "denied_gpt_001"}
            )
            assert denied.isError
        storage.set_tokens.assert_awaited_once()


async def test_cannot_escalate_or_move_credentials_between_registrations(client, mcp):
    async with linked(client, mcp) as (http, owner, first):
        response = await client.post(URL, headers=owner, json={"name": "not offered", "domains": ["memory"]})
        assert response.status_code == 400
        second = (await client.post(URL, headers=owner, json={"name": "Another", "domains": ["tasks"]})).json()
        form = await authorize(client, owner, first)
        wrong = {**form, "client_id": second["id"], "client_secret": second["client_secret"]}
        assert (await http.post(TOKEN, data=wrong)).json()["error"] == "invalid_grant"
        tokens = (await http.post(TOKEN, data=form)).json()
        refresh = dict(grant_type="refresh_token", resource=RESOURCE, refresh_token=tokens["refresh_token"])
        assert (await http.post(TOKEN, data=refresh, auth=(second["id"], second["client_secret"]))).status_code == 400
        async with client.session_factory.begin() as db:
            await db.execute(
                update(ChatGPTClient)
                .where(ChatGPTClient.id == first["id"])
                .values(expires_at=utc_now() - timedelta(seconds=1))
            )
        assert (await http.post(TOKEN, data=refresh, auth=(first["id"], first["client_secret"]))).status_code == 400
        assert (await http.post("/mcp", headers=bearer(tokens["access_token"]), json=RPC)).status_code == 401
        assert (await consent(client, owner, query(first))).status_code == 400


async def test_separate_consent_page_blocks_framing_and_caching(tmp_path, monkeypatch):
    from app import main

    (tmp_path / "index.html").write_text("LifeOS")
    monkeypatch.setattr(main, "STATIC_DIR", tmp_path)
    page = await main.spa_files("connect/chatgpt")
    assert "no-store" in page.headers["cache-control"]
    assert page.headers["content-security-policy"] == "frame-ancestors 'none'"
    assert page.headers["referrer-policy"] == "no-referrer"


async def test_exact_connector_callback(client, mcp):
    async with linked(client, mcp) as (http, owner, original):
        callback = "https://chatgpt.com/connector/oauth/-example_1"
        body = {"name": "Personal", "domains": ["tasks"]}
        for bad in (callback + "?x", callback + "/extra", callback + "#frag", callback.replace(".com/", ".com.evil/")):
            assert (await client.post(URL, headers=owner, json={**body, "redirect_uri": bad})).status_code == 422
        assert (await consent(client, owner, query(original, redirect_uri=callback))).status_code == 400
        registration = (await client.post(URL, headers=owner, json={**body, "redirect_uri": callback})).json()
        assert (await consent(client, owner, query(registration, redirect_uri=callback + "2"))).status_code == 400
        args = query(registration, redirect_uri=callback, scope="offline_access lifeos", ui_locales="en-US")
        for decision in ("deny", "allow"):
            response = await consent(client, owner, args, decision)
            redirect = response.json()["redirect"]
            assert redirect.startswith(callback + "?")
        code = parse_qs(urlsplit(redirect).query)["code"][0]
        form = dict(
            client_id=registration["id"],
            client_secret=registration["client_secret"],
            grant_type="authorization_code",
            code=code,
            resource=RESOURCE,
            code_verifier=VERIFIER,
            redirect_uri=CALLBACK,
        )
        assert (await http.post(TOKEN, data=form)).status_code == 400
        form["redirect_uri"] = callback
        assert (await http.post(TOKEN, data=form)).status_code == 200
