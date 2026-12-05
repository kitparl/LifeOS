
from datetime import timedelta

from jose import JWTError
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import new_id
from app.core.exceptions import BadRequestError, ConflictError, UnauthorizedError, get_or_404
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
    verify_token_type,
)
from app.core.timezone import utc_now
from app.modules.auth.google_auth import verify_google_id_token
from app.modules.auth.models import RefreshSession
from app.modules.auth.repository import UserRepository
from app.modules.auth.schemas import RegisterRequest, UsernameChangeRequest, UserUpdateRequest
from app.modules.auth.username_rules import normalize_username, validate_username


class AuthService:
    def __init__(self, db: AsyncSession):
        self.repo = UserRepository(db)
        self.db = db

    async def register(self, data: RegisterRequest):
        if await self.repo.get_by_email(data.email):
            raise ConflictError("Email already registered")
        if await self.repo.get_by_username(data.username):
            raise ConflictError("Username already taken")
        try:
            user = await self.repo.create(
                data.email,
                hash_password(data.password),
                data.display_name,
                data.username,
            )
        except IntegrityError:
            await self.db.rollback()
            raise ConflictError("Email or username already registered",) from None
        return user

    async def login(self, identifier: str, password: str):
        user = await self.repo.get_by_identifier(identifier)
        if user is None or not verify_password(password, user.hashed_password):
            raise UnauthorizedError("Invalid credentials")
        return user

    async def google_login(self, credential: str):
        """Log in an existing user via a verified Google ID token. Never creates users."""
        email = await verify_google_id_token(credential)
        user = await self.repo.get_by_email(email)
        if user is None:
            raise UnauthorizedError("User not found. Please contact your administrator to get access.")
        return user

    async def open_session(self, user_id: str) -> tuple[str, str]:
        now = utc_now()
        await self.db.execute(delete(RefreshSession).where(
            RefreshSession.user_id == user_id, RefreshSession.expires_at <= now,
        ))
        session_id, token_id = new_id(), new_id()
        expires_at = now + timedelta(days=get_settings().refresh_token_expire_days)
        self.db.add(RefreshSession(id=session_id, user_id=user_id, token_id=token_id, expires_at=expires_at))
        await self.db.flush()
        return create_access_token(user_id), create_refresh_token(user_id, session_id, token_id, expires_at)

    @staticmethod
    def _read_session(token: str) -> tuple[str, str, str]:
        try:
            payload = decode_token(token)
            user_id = verify_token_type(payload, "refresh")
            session_id, token_id = payload.get("sid"), payload.get("jti")
            if not isinstance(session_id, str) or not isinstance(token_id, str):
                raise JWTError("Missing session claims")
        except JWTError as exc:
            raise UnauthorizedError("Invalid refresh token") from exc
        return user_id, session_id, token_id

    async def refresh_session(self, token: str) -> tuple[str, str]:
        user_id, session_id, token_id = self._read_session(token)
        now = utc_now()
        expires_at = now + timedelta(days=get_settings().refresh_token_expire_days)
        next_token_id = new_id()
        rotated = await self.db.scalar(
            update(RefreshSession)
            .where(
                RefreshSession.id == session_id, RefreshSession.user_id == user_id,
                RefreshSession.token_id == token_id, RefreshSession.expires_at > now,
            )
            .values(token_id=next_token_id, expires_at=expires_at)
            .returning(RefreshSession.id)
        )
        if rotated is None or await self.repo.get_by_id(user_id) is None:
            raise UnauthorizedError("Invalid refresh token")
        return create_access_token(user_id), create_refresh_token(user_id, session_id, next_token_id, expires_at)

    async def close_session(self, token: str) -> None:
        try:
            user_id, session_id, _ = self._read_session(token)
        except UnauthorizedError:
            return
        await self.db.execute(delete(RefreshSession).where(
            RefreshSession.id == session_id, RefreshSession.user_id == user_id,
        ))

    async def update_profile(self, user_id: str, data: UserUpdateRequest):
        user = get_or_404(await self.repo.get_by_id(user_id), "User not found")
        return await self.repo.update(user, display_name=data.display_name, timezone=data.timezone)

    async def change_password(self, user_id: str, current_password: str, new_password: str) -> None:
        user = get_or_404(await self.repo.get_by_id(user_id), "User not found")
        if not verify_password(current_password, user.hashed_password):
            raise BadRequestError("Current password is incorrect")
        await self.repo.update(user, hashed_password=hash_password(new_password))
        await self.db.execute(delete(RefreshSession).where(RefreshSession.user_id == user_id))

    async def check_username_availability(
        self, username: str, *, exclude_user_id: str | None = None
    ) -> tuple[str, bool, str | None]:
        try:
            normalized = validate_username(username)
        except ValueError as e:
            return normalize_username(username) or username, False, str(e)
        existing = await self.repo.get_by_username(normalized)
        if existing is not None and existing.id != exclude_user_id:
            return normalized, False, "Username already taken"
        return normalized, True, None

    async def change_username(self, user_id: str, data: UsernameChangeRequest):
        user = get_or_404(await self.repo.get_by_id(user_id), "User not found")
        new_username = data.username  # already validated/normalized by schema
        if new_username == user.username:
            return user
        taken = await self.repo.get_by_username(new_username)
        if taken is not None and taken.id != user_id:
            raise ConflictError("Username already taken")
        old = user.username
        try:
            user = await self.repo.update(
                user,
                username=new_username,
                username_changed_at=utc_now(),
                username_change_count=(user.username_change_count or 0) + 1,
            )
            await self.repo.add_username_history(
                user_id=user.id,
                old_username=old,
                new_username=new_username,
                changed_by=user.id,
                reason=data.reason,
            )
        except IntegrityError:
            await self.db.rollback()
            raise ConflictError("Username already taken",) from None
        return user

    async def list_username_history(
        self, user_id: str, limit: int = 25, offset: int = 0
    ):
        return await self.repo.list_username_history(user_id, limit=limit, offset=offset)

    async def search_users(
        self, q: str, limit: int, offset: int = 0, *, include_email: bool
    ):
        return await self.repo.search_users(
            q, limit=limit, offset=offset, include_email=include_email
        )
