from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.domain.user import User
from app.shared.config.settings import settings
from app.shared.security.security import verify_password


class AuthProviderError(Exception):
    """Raised when an external auth provider rejects or cannot complete a request."""

    def __init__(
        self,
        message: str = "Auth provider request failed",
        *,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class SupabaseAuthUser:
    id: uuid.UUID
    email: str | None = None
    phone: str | None = None
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True)
class SupabaseAuthSession:
    access_token: str
    refresh_token: str | None
    expires_in: int | None
    token_type: str
    user: SupabaseAuthUser


_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def build_supabase_auth_email(username: str) -> str:
    normalized = username.strip()
    if _EMAIL_PATTERN.fullmatch(normalized):
        return normalized.lower()

    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")[:24] or "user"
    digest = hashlib.sha256(normalized.lower().encode("utf-8")).hexdigest()[:32]
    return f"{slug}.{digest}@{settings.SUPABASE_AUTH_EMAIL_DOMAIN}"


def build_supabase_password_login_payload(identifier: str, password: str) -> dict[str, str]:
    normalized = identifier.strip()
    if _EMAIL_PATTERN.fullmatch(normalized):
        return {"email": normalized.lower(), "password": password}
    if re.fullmatch(r"\+?[0-9][0-9 -]{5,29}", normalized):
        return {"phone": re.sub(r"[\s-]+", "", normalized), "password": password}
    return {"email": build_supabase_auth_email(normalized), "password": password}


def build_supabase_user_metadata(user: User | None = None, **values: Any) -> dict[str, Any]:
    metadata: dict[str, Any] = {}
    if user is not None:
        metadata.update(
            {
                "local_user_id": str(user.id),
                "username": user.username,
                "phone": user.phone,
                "real_name": user.real_name,
                "tenant_id": str(user.company_id),
                "role": user.role,
                "auth_version": int(user.auth_version or 0),
            }
        )
    metadata.update({key: value for key, value in values.items() if value is not None})
    return metadata


class LocalAuthProvider:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def authenticate(self, identifier: str, password: str) -> User | None:
        normalized = identifier.strip()
        result = await self.db.execute(
            select(User).where(or_(User.username == normalized, User.phone == normalized))
        )
        user = result.scalar_one_or_none()
        if user is None or not user.password_hash or not verify_password(password, user.password_hash):
            return None
        return user


class SupabaseAuthProvider:
    def __init__(self) -> None:
        auth_url = (settings.SUPABASE_AUTH_URL or "").strip()
        if not auth_url and settings.SUPABASE_API_URL:
            auth_url = f"{settings.SUPABASE_API_URL.rstrip('/')}/auth/v1"
        self.auth_url = auth_url.rstrip("/")
        self.anon_key = settings.SUPABASE_ANON_KEY or ""
        self.service_role_key = settings.SUPABASE_SERVICE_ROLE_KEY or ""
        self.timeout = settings.SUPABASE_REQUEST_TIMEOUT_SECONDS

    async def sign_in_with_password(self, identifier: str, password: str) -> SupabaseAuthSession:
        payload = await self._request(
            "POST",
            "/token",
            key=self.anon_key,
            params={"grant_type": "password"},
            json=build_supabase_password_login_payload(identifier, password),
        )
        return self._parse_session(payload)

    async def refresh_session(self, refresh_token: str) -> SupabaseAuthSession:
        payload = await self._request(
            "POST",
            "/token",
            key=self.anon_key,
            params={"grant_type": "refresh_token"},
            json={"refresh_token": refresh_token},
        )
        return self._parse_session(payload)

    async def get_user_for_access_token(self, access_token: str) -> SupabaseAuthUser:
        payload = await self._request(
            "GET",
            "/user",
            key=self.anon_key,
            bearer=access_token,
        )
        return self._parse_user(payload)

    async def create_user(
        self,
        *,
        email: str,
        password: str,
        phone: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SupabaseAuthUser:
        body: dict[str, Any] = {
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": metadata or {},
        }
        if phone:
            body["phone"] = re.sub(r"[\s-]+", "", phone.strip())
            body["phone_confirm"] = True
        payload = await self._request(
            "POST",
            "/admin/users",
            key=self.service_role_key,
            json=body,
        )
        return self._parse_user(payload)

    async def update_user_password(self, auth_user_id: uuid.UUID, password: str) -> SupabaseAuthUser:
        return await self.update_user(auth_user_id, password=password)

    async def update_user(
        self,
        auth_user_id: uuid.UUID,
        *,
        password: str | None = None,
        phone: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SupabaseAuthUser:
        body: dict[str, Any] = {}
        if password is not None:
            body["password"] = password
        if phone is not None:
            body["phone"] = re.sub(r"[\s-]+", "", phone.strip())
            body["phone_confirm"] = True
        if metadata is not None:
            body["user_metadata"] = metadata
        if not body:
            raise AuthProviderError("Supabase Auth update has no changes")
        payload = await self._request(
            "PUT",
            f"/admin/users/{auth_user_id}",
            key=self.service_role_key,
            json=body,
        )
        return self._parse_user(payload)

    async def delete_user(self, auth_user_id: uuid.UUID) -> None:
        await self._request(
            "DELETE",
            f"/admin/users/{auth_user_id}",
            key=self.service_role_key,
        )

    async def sign_out(self, access_token: str) -> None:
        await self._request(
            "POST",
            "/logout",
            key=self.anon_key,
            bearer=access_token,
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        key: str,
        bearer: str | None = None,
        params: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.auth_url or not key:
            raise AuthProviderError("Supabase Auth is not configured")
        headers = {
            "apikey": key,
            "Authorization": f"Bearer {bearer or key}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout, trust_env=False) as client:
                response = await client.request(
                    method,
                    f"{self.auth_url}{path}",
                    headers=headers,
                    params=params,
                    json=json,
                )
        except httpx.HTTPError as exc:
            raise AuthProviderError("Supabase Auth request failed") from exc

        if response.status_code >= 400:
            raise AuthProviderError(
                "Supabase Auth rejected the request",
                status_code=response.status_code,
            )
        if response.status_code == 204 or not response.content:
            return {}
        try:
            payload = response.json()
        except ValueError as exc:
            raise AuthProviderError("Supabase Auth returned an invalid response") from exc
        if not isinstance(payload, dict):
            raise AuthProviderError("Supabase Auth returned an invalid response")
        return payload

    @staticmethod
    def _parse_user(payload: Any) -> SupabaseAuthUser:
        if not isinstance(payload, dict):
            raise AuthProviderError("Supabase Auth response does not contain a user")
        raw_id = payload.get("id")
        try:
            parsed_id = uuid.UUID(str(raw_id))
        except (TypeError, ValueError) as exc:
            raise AuthProviderError("Supabase Auth user id is invalid") from exc
        email = payload.get("email")
        phone = payload.get("phone")
        metadata = payload.get("user_metadata")
        return SupabaseAuthUser(
            id=parsed_id,
            email=email if isinstance(email, str) else None,
            phone=phone if isinstance(phone, str) else None,
            metadata=metadata if isinstance(metadata, dict) else None,
        )

    @classmethod
    def _parse_session(cls, payload: dict[str, Any]) -> SupabaseAuthSession:
        user_payload = payload.get("user")
        access_token = payload.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise AuthProviderError("Supabase Auth response does not contain an access token")
        refresh_token = payload.get("refresh_token")
        expires_in = payload.get("expires_in")
        token_type = payload.get("token_type")
        return SupabaseAuthSession(
            access_token=access_token,
            refresh_token=refresh_token if isinstance(refresh_token, str) else None,
            expires_in=expires_in if isinstance(expires_in, int) else None,
            token_type=token_type if isinstance(token_type, str) else "bearer",
            user=cls._parse_user(user_payload),
        )
