"""Shared parts of the short-lived links that let a bot send one file, because MCP itself carries no files.

Each module keeps its own link table. Only a hash of a token is stored.
"""

import asyncio
import hashlib
import secrets
from datetime import datetime, timedelta

from fastapi import Request
from fastapi.security import HTTPBearer
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.exceptions import BadRequestError, PayloadTooLargeError

UPLOAD_LINK_TTL = timedelta(minutes=15)
UPLOAD_SECONDS = 120

upload_token = HTTPBearer(auto_error=False, scheme_name="UploadLinkToken")


class NewUploadLink(BaseModel):
    token: str
    expires_at: datetime


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def _read_body(request: Request, limit: int) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise PayloadTooLargeError("File too large")
    return bytes(body)


async def receive_file(request: Request) -> bytes:
    """The raw request body, bounded in size and time."""
    try:
        return await asyncio.wait_for(_read_body(request, get_settings().max_upload_bytes), UPLOAD_SECONDS)
    except asyncio.TimeoutError:
        raise BadRequestError("The upload took too long") from None
