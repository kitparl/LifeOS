"""Keys created in Integrations, from the REST API through to the MCP endpoint."""

import hashlib
from datetime import timedelta

import pytest
from app.core.config import Settings
from app.core.timezone import utc_now
from app.main import app as main_app
from app.modules.integrations.mcp.models import UserKey
from app.modules.integrations.mcp.server import Endpoint, build_policy, create_endpoint
from sqlalchemy import select, update

from .conftest import KEY, ORIGIN
from .test_transport import HEADERS, RPC, transport

API = "/api/v1/integrations/mcp"


async def sign_up(client, name):
    body = {"username": name, "email": f"{name}@example.com", "password": "password123", "display_name": name}
    reply = await client.post("/api/v1/auth/register", json=body)
    assert reply.status_code == 201, reply.text
    return {"Authorization": f"Bearer {reply.json()['access_token']}"}


def bearer(key):
    return {**HEADERS, "Authorization": f"Bearer {key}"}


def tool_call(name, **arguments):
    return {**RPC, "method": "tools/call", "params": {"name": f"lifeos_{name}", "arguments": arguments}}


@pytest.fixture
def mcp(client, registry):
    endpoint = Endpoint(build_policy(registry, "", True, ORIGIN), registry, client.session_factory)
    main_app.state.mcp_endpoint = endpoint
    yield endpoint
    main_app.state.mcp_endpoint = None


async def create(client, headers, **body):
    reply = await client.post(f"{API}/keys", headers=headers, json={"name": "Laptop", "domains": ["tasks"], **body})
    assert reply.status_code == 201, reply.text
    return reply.json()


async def test_key_lifecycle(client, mcp):
    owner, other = await sign_up(client, "first_user"), await sign_up(client, "second_user")
    made = await create(client, owner, write=True)
    status = await client.get(API, headers=owner)
    assert status.json()["url"] == ORIGIN + "/mcp"
    assert [(k["name"], k["domains"], k["write"]) for k in status.json()["keys"]] == [("Laptop", ["tasks"], True)]
    assert made["key"] not in status.text
    async with client.session_factory() as db:
        row = (await db.execute(select(UserKey))).scalar_one()
        assert row.key_hash == hashlib.sha256(made["key"].encode()).hexdigest()

    async with mcp.run(), transport(mcp) as http:
        task = tool_call("create_task", title="From Claude", idempotency_key="user-key-1")
        assert not (await http.post("/mcp", headers=bearer(made["key"]), json=task)).json()["result"]["isError"]
        assert "From Claude" in (await client.get("/api/v1/tasks", headers=owner)).text
        assert "From Claude" not in (await client.get("/api/v1/tasks", headers=other)).text

        # Only the owner can see or revoke it, and revoking works on the very next request.
        assert (await client.get(API, headers=other)).json()["keys"] == []
        assert (await client.delete(f"{API}/keys/{made['id']}", headers=other)).status_code == 404
        assert (await http.post("/mcp", headers=bearer(made["key"]), json=RPC)).status_code == 200
        assert (await client.delete(f"{API}/keys/{made['id']}", headers=owner)).status_code == 204
        assert (await http.post("/mcp", headers=bearer(made["key"]), json=RPC)).status_code == 401


async def test_read_only_key_sees_only_its_tools_until_it_expires(client, mcp):
    made = await create(client, await sign_up(client, "reader"))
    async with mcp.run(), transport(mcp) as http:
        listing = (await http.post("/mcp", headers=bearer(made["key"]), json=RPC)).json()["result"]["tools"]
        assert {t["name"] for t in listing} == {
            "lifeos_get_local_time",
            "lifeos_get_task",
            "lifeos_get_task_summary",
            "lifeos_list_tasks",
            "lifeos_search",
            "lifeos_search_tasks",
        }
        denied = tool_call("create_task", title="No", idempotency_key="user-key-2")
        assert (await http.post("/mcp", headers=bearer(made["key"]), json=denied)).json()["result"]["isError"]
        async with client.session_factory.begin() as db:
            await db.execute(update(UserKey).values(expires_at=utc_now() - timedelta(seconds=1)))
        assert (await http.post("/mcp", headers=bearer(made["key"]), json=RPC)).status_code == 401


async def test_offered_access_marks_private_areas(client, mcp):
    headers = await sign_up(client, "curious")
    offered = {d["name"]: d for d in (await client.get(API, headers=headers)).json()["domains"]}
    assert {name for name, d in offered.items() if d["private"]} == {"finance", "health", "notes", "qa"}
    assert {name for name, d in offered.items() if not d["writable"]} == {"dsa", "news"}
    assert offered.keys() == {
        "calendar",
        "communication",
        "dsa",
        "finance",
        "goals",
        "habits",
        "health",
        "news",
        "notes",
        "planner",
        "qa",
        "routines",
        "running",
        "tasks",
        "travel",
        "wishlist",
    }
    for domain in ("memory", "knowledge", "context", "unknown"):
        reply = await client.post(f"{API}/keys", headers=headers, json={"name": "x", "domains": ["tasks", domain]})
        assert reply.status_code == 400
    for bad in ({"domains": []}, {"name": " "}, {"expires_in_days": 9999}):
        body = {"name": "x", "domains": ["tasks"], **bad}
        assert (await client.post(f"{API}/keys", headers=headers, json=body)).status_code == 422
    await create(client, headers, domains=["calendar"], write=True)
    async with client.session_factory() as db:
        scopes = (await db.execute(select(UserKey.scopes))).scalar_one()
    assert scopes == "calendar:read calendar:write context:read"


async def test_private_areas_work_only_for_keys_that_include_them(client, mcp):
    headers = await sign_up(client, "private")
    plain = await create(client, headers, domains=["tasks"], write=True)
    reader = await create(client, headers, domains=["health", "notes"])
    writer = await create(client, headers, domains=["health", "notes"], write=True)
    note = tool_call("create_note", content="Buy milk", idempotency_key="private-1")
    reading = tool_call("log_measurement", kind="weight", weight_kg=70, idempotency_key="private-2")
    async with mcp.run(), transport(mcp) as http:
        for key, refused in ((plain, True), (reader, True), (writer, False)):
            for body in (note, reading):
                result = (await http.post("/mcp", headers=bearer(key["key"]), json=body)).json()["result"]
                assert result["isError"] is refused
        listing = (await http.post("/mcp", headers=bearer(writer["key"]), json=RPC)).json()["result"]["tools"]
    names = {t["name"] for t in listing}
    assert "lifeos_list_recent_notes" in names
    assert not names & {"lifeos_list_memory", "lifeos_search_knowledge", "lifeos_list_expenses"}


async def test_off_by_default_but_old_keys_can_still_be_revoked(client, mcp):
    headers = await sign_up(client, "paused")
    made = await create(client, headers)
    main_app.state.mcp_endpoint = None
    status = (await client.get(API, headers=headers)).json()
    assert status["enabled"] is False and status["url"] is None and len(status["keys"]) == 1
    body = {"name": "x", "domains": ["tasks"]}
    assert (await client.post(f"{API}/keys", headers=headers, json=body)).status_code == 409
    assert (await client.delete(f"{API}/keys/{made['id']}", headers=headers)).status_code == 204
    assert (await client.get(API)).status_code == 401


async def test_operator_policy_caps_user_keys(client, mcp, endpoint):
    made = await create(client, await sign_up(client, "capped"), write=True)
    policy = endpoint.policy.model_copy(update={"writes": False})
    for user_keys, expected in ((False, 401), (True, 200)):
        service = Endpoint(policy.model_copy(update={"user_keys": user_keys}), mcp.registry, mcp.factory)
        async with service.run(), transport(service) as http:
            assert (await http.post("/mcp", headers=bearer(KEY), json=RPC)).status_code == 200
            reply = await http.post("/mcp", headers=bearer(made["key"]), json=RPC)
            assert reply.status_code == expected
    assert "lifeos_create_task" not in reply.text and "lifeos_list_tasks" in reply.text


async def test_unknown_keys_share_a_budget_that_spares_the_owner(client, mcp):
    made = await create(client, await sign_up(client, "busy"))
    async with mcp.run(), transport(mcp) as http:
        assert (await http.get("/mcp/ready", headers=bearer(made["key"]))).status_code == 200
        codes = [(await http.get("/mcp/ready", headers=bearer(f"los_guess{i}"))).status_code for i in range(181)]
        assert codes[0] == 401 and codes[-1] == 429
        assert (await http.get("/mcp/ready", headers=bearer(made["key"]))).status_code == 200


def test_switch_and_origin():
    assert isinstance(create_endpoint("", user_keys=True, origin=ORIGIN), Endpoint)
    assert isinstance(create_endpoint("", user_keys=True, origin="http://127.0.0.1:8000"), Endpoint)
    for origin in ("", "http://lifeos.example.org", "http://127.0.0.1.example.org", ORIGIN + "/app"):
        assert create_endpoint("", user_keys=True, origin=origin) is None
    assert create_endpoint("/missing.json", user_keys=True, origin=ORIGIN) is None
    production = dict(_env_file=None, ENV="production", secret_key="x" * 32, INTEGRATION_ENC_KEY="y")
    assert Settings(**production).mcp_enabled is False and Settings(**production).mcp_origin == ""
    assert Settings(**production, PUBLIC_BASE_URL=ORIGIN + "/").mcp_origin == ORIGIN
    assert Settings(_env_file=None, ENV="dev").mcp_origin == "http://127.0.0.1:8000"
