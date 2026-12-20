"""Failures whose details are safe to return. Other exception text never leaves the server."""

from fastapi import status

from app.core.exceptions import AppError


class Refused(AppError):
    """Carry a fixed reason code and field names. Never put record content or caller input in either."""

    def __init__(self, reason: str, *fields: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        super().__init__(reason)
        self.reason, self.fields, self.status_code = reason, list(fields), status_code


class Candidates(Exception):
    """Only pass previously authorized LifeOS entity IDs."""

    def __init__(self, ids: list[str]):
        self.ids = ids[:5]


def require_distinct(matches: list[str], reviewed: list[str]) -> None:
    """Stop unless the caller has already reviewed every possible duplicate."""
    if set(matches) - set(reviewed):
        raise Candidates(matches)
