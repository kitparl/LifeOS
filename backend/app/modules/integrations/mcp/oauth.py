"""ChatGPT OAuth discovery and form-encoded token exchange on the existing MCP listener."""

import base64
import logging

from fastapi import Request, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.responses import JSONResponse

from .chatgpt import OFFLINE, SCOPE, ChatGPTService, parameters
from .config import Policy

logger = logging.getLogger(__name__)
DISCOVERY = "/.well-known/oauth-authorization-server"
TOKEN = "/mcp/oauth/token"
NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


def metadata(policy: Policy) -> JSONResponse:
    return JSONResponse(
        dict(
            issuer=policy.origin,
            authorization_endpoint=policy.origin + "/connect/chatgpt",
            token_endpoint=policy.origin + TOKEN,
            scopes_supported=[SCOPE, OFFLINE],
            response_types_supported=["code"],
            grant_types_supported=["authorization_code", "refresh_token"],
            token_endpoint_auth_methods_supported=["client_secret_basic", "client_secret_post"],
            code_challenge_methods_supported=["S256"],
            authorization_response_iss_parameter_supported=True,
        )
    )


async def token(request: Request, policy: Policy, factory: async_sessionmaker[AsyncSession]) -> JSONResponse:
    invalid = JSONResponse({"error": "invalid_request"}, status.HTTP_400_BAD_REQUEST, headers=NO_STORE)
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/x-www-form-urlencoded":
        return invalid
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 16384:
            return JSONResponse({"error": "invalid_request"}, status.HTTP_413_CONTENT_TOO_LARGE, headers=NO_STORE)
        body.extend(chunk)
    try:
        args = parameters(body.decode())
        if "authorization" in request.headers:
            scheme, _, raw = request.headers["authorization"].partition(" ")
            if (
                scheme.lower() != "basic"
                or len(request.headers.getlist("authorization")) != 1
                or "client_secret" in args
            ):
                return invalid
            client_id, secret = base64.b64decode(raw, validate=True).decode("ascii").split(":", 1)
            if args.get("client_id", client_id) != client_id:
                return invalid
            args.update(client_id=client_id, client_secret=secret)
    except ValueError:
        return invalid

    async with factory.begin() as db:
        payload = await ChatGPTService(db).exchange(args, policy.resource)
    if error := payload.get("error"):
        logger.warning("MCP ChatGPT token rejected reason=%s", error)
        if error == "invalid_client":
            return JSONResponse(
                payload, status.HTTP_401_UNAUTHORIZED, headers={**NO_STORE, "WWW-Authenticate": "Basic"}
            )
        return JSONResponse(payload, status.HTTP_400_BAD_REQUEST, headers=NO_STORE)
    return JSONResponse(payload, headers=NO_STORE)
