"""The result and replay rule of tools that hand out an upload link."""

from datetime import datetime

from fastapi import status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.timezone import as_utc, utc_now
from app.modules.files.upload_links import NewUploadLink

from ..errors import Refused
from ..registry import Context, Write, WriteResult


class UploadLink(WriteResult):
    """Send the file with PUT as the raw request body. Nothing is stored until that request succeeds."""

    upload_url: str
    authorization: str = Field(description="Value of the Authorization header. Keep it secret.")
    expires_at: datetime
    max_bytes: int
    command: str = Field(description="Ready to run after replacing the file name after -T.")


class UploadRequest(Write):
    async def authorize_replay(self, ctx: Context, saved: BaseModel) -> None:
        if isinstance(saved, UploadLink) and as_utc(saved.expires_at) <= utc_now():
            raise Refused("upload_link_expired_use_a_new_key", "idempotency_key", status_code=status.HTTP_409_CONFLICT)


def public_origin() -> str:
    origin = get_settings().mcp_origin
    if not origin:
        raise Refused("public_base_url_not_configured")
    return origin


def link_fields(path: str, link: NewUploadLink, placeholder: str) -> dict[str, object]:
    url, authorization = f"{public_origin()}{path}", f"Bearer {link.token}"
    return dict(
        upload_url=url,
        authorization=authorization,
        expires_at=link.expires_at,
        max_bytes=get_settings().max_upload_bytes,
        command=f"curl --fail-with-body -T {placeholder} -H 'Authorization: {authorization}' '{url}'",
    )
