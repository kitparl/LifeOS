import hashlib
import json
from datetime import timedelta

import pytest
from app.core.timezone import utc_now
from app.main import app as main_app
from app.modules.auth.models import User
from app.modules.integrations.mcp.auth import Principal
from app.modules.integrations.mcp.config import Grant, Policy
from app.modules.integrations.mcp.server import Endpoint, build_policy
from app.modules.integrations.mcp.tools import build_registry
from app.modules.integrations.notifications.subscriber import register_subscribers
from jsonschema import validate

KEY = "los_test-credential-used-only-in-the-fixture"
ORIGIN = "https://lifeos.example.org"


@pytest.fixture
def mcp(client, registry):
    endpoint = Endpoint(build_policy(registry, "", True, ORIGIN), registry, client.session_factory)
    main_app.state.mcp_endpoint = endpoint
    yield endpoint
    main_app.state.mcp_endpoint = None


@pytest.fixture(scope="session")
def registry():
    return build_registry()


@pytest.fixture
async def endpoint(client, registry):
    register_subscribers()
    async with client.session_factory.begin() as db:
        for user in ("alice", "bob"):
            db.add(
                User(
                    id=user,
                    email=user + "@example.org",
                    username=user,
                    hashed_password="unused",
                    timezone="Asia/Kolkata",
                )
            )
    grant = Grant(
        user_id="alice",
        client_id="test",
        key_sha256=hashlib.sha256(KEY.encode()).hexdigest(),
        expires_at=utc_now() + timedelta(days=1),
        scopes=set().union(*(cap.scopes for cap in registry.tools.values())),
    )
    config = Policy(
        origin=ORIGIN,
        grants=[grant],
        domains={cap.domain for cap in registry.tools.values()},
        sensitive_tools={n for n, c in registry.tools.items() if c.risk not in ("read", "write")},
        writes=True,
    )
    return Endpoint(config, registry, client.session_factory)


@pytest.fixture
def actor(endpoint):
    grant = endpoint.policy.grants[0]
    return Principal(grant, grant.scopes)


@pytest.fixture
def call(endpoint, actor):
    async def run(name, /, *, error=None, who=actor, **arguments):
        name = "lifeos_" + name
        result = await endpoint.executor.call(who, name, arguments)
        body = json.loads(result.content[0].text)
        if error:
            assert result.isError and body["error"] == error, body
        else:
            assert not result.isError, body
            assert result.structuredContent == body
            validate(body, endpoint.registry.tools[name].tool.outputSchema)
        return body

    return run


@pytest.fixture
def keys():
    """Fresh operation keys, as a client would send."""
    numbers = iter(range(1000))
    return lambda: {"idempotency_key": f"operation-{next(numbers)}"}


@pytest.fixture
def bob(actor):
    grant = Grant(
        user_id="bob",
        client_id="bob",
        key_sha256="b" * 64,
        expires_at=utc_now() + timedelta(days=1),
        scopes=actor.scopes,
    )
    return Principal(grant, grant.scopes)
