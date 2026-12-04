"""Supabase Auth identity verification; no client claims are trusted alone."""
from __future__ import annotations

import base64
import json
import math
import time
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db_session
from app.models import User

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedIdentity:
    id: UUID
    email: str | None = None


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired authentication.", headers={"WWW-Authenticate": "Bearer"})


def verify_supabase_token(token: str, settings: Settings) -> AuthenticatedIdentity:
    """Ask the configured Supabase Auth server to authenticate the bearer.

    The remote Auth service verifies its own signing configuration; the
    decoded claims below are only considered after a successful server check.
    """
    base = (settings.supabase_url or "").rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme != "https" or not parsed.netloc or not settings.supabase_anon_key:
        raise HTTPException(status_code=503, detail="Authentication is not configured.")
    if len(token) > 16384:
        raise _unauthorized()
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed token")
        with httpx.Client(timeout=httpx.Timeout(5.0), follow_redirects=False) as client:
            response = client.get(f"{base}/auth/v1/user", headers={"Authorization": f"Bearer {token}", "apikey": settings.supabase_anon_key})
        if response.status_code in (400, 401, 403):
            raise _unauthorized()
        if response.status_code != 200:
            raise HTTPException(status_code=503, detail="Authentication service is unavailable.")
        user = response.json()
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
        subject = UUID(payload["sub"])
        audience = payload.get("aud")
        if (str(subject) != str(UUID(user["id"])) or payload.get("iss") != f"{base}/auth/v1"
                or not (audience == "authenticated" or isinstance(audience, list) and "authenticated" in audience)
                or isinstance(payload.get("exp"), bool) or not isinstance(payload.get("exp"), (int, float))
                or not math.isfinite(payload["exp"]) or payload["exp"] <= time.time()):
            raise ValueError("Invalid claims")
        email = user.get("email")
        if not isinstance(email, str) or not email or len(email) > 320:
            raise ValueError("Verified identity lacks an email")
        return AuthenticatedIdentity(id=subject, email=email)
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail="Authentication service is unavailable.") from exc
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError) as exc:
        raise _unauthorized() from exc


def get_authenticated_identity(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedIdentity:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()
    return verify_supabase_token(credentials.credentials, settings)


def get_current_user(
    identity: AuthenticatedIdentity = Depends(get_authenticated_identity),
    db: Session = Depends(get_db_session),
) -> User:
    """Provision by verified subject, never link existing accounts by email."""
    user = db.query(User).filter_by(supabase_subject=identity.id).one_or_none()
    if user is not None:
        return user
    if not identity.email:
        raise HTTPException(status_code=403, detail="Account provisioning is unavailable.")
    stmt = insert(User).values(supabase_subject=identity.id, name="AgentX user", email=identity.email).on_conflict_do_nothing()
    try:
        db.execute(stmt)
        db.commit()
    except Exception:
        db.rollback()
        raise
    user = db.query(User).filter_by(supabase_subject=identity.id).one_or_none()
    if user is None:
        raise HTTPException(status_code=409, detail="Account requires manual identity review.")
    return user
