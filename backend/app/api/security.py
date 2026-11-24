"""Request authentication for the API.

Two accepted credentials:
- Authorization: Bearer <token>  — a session token from /api/auth/login (role user|admin)
- X-API-Key: <APP_API_TOKEN>     — the legacy shared server key, treated as admin

`require_user` gates every authenticated route; `require_admin` additionally demands
the admin role. No valid credential -> 401; valid non-admin on an admin route -> 403.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import Header, HTTPException, Request

from ..db import repo
from ..services.auth import token_hash

ADMIN = "admin"
USER = "user"


class Identity:
    def __init__(self, role: str, via: str, user: dict | None = None):
        self.role = role
        self.via = via  # "bearer" | "api_key"
        self.user = user  # users row when authenticated via bearer

    @property
    def is_admin(self) -> bool:
        return self.role == ADMIN


def _bearer_token(authorization: Optional[str]) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        tok = authorization[7:].strip()
        return tok or None
    return None


def identify(request: Request, x_api_key: Optional[str], authorization: Optional[str]) -> Identity | None:
    st = request.app.state.app
    tok = _bearer_token(authorization)
    if tok:
        user = repo.user_for_token(st.db, token_hash(tok), datetime.now(timezone.utc))
        if user:
            # a valid session governs the request even when the legacy key is also sent
            return Identity(user["role"], "bearer", user)
    server_key = st.settings.app_api_token
    if server_key and x_api_key == server_key:
        return Identity(ADMIN, "api_key")
    return None


def require_user(request: Request, x_api_key: Optional[str] = Header(default=None),
                 authorization: Optional[str] = Header(default=None)) -> Identity:
    ident = identify(request, x_api_key, authorization)
    if ident is None:
        raise HTTPException(401, "invalid or missing credentials")
    request.state.identity = ident
    return ident


def require_admin(request: Request, x_api_key: Optional[str] = Header(default=None),
                  authorization: Optional[str] = Header(default=None)) -> Identity:
    ident = identify(request, x_api_key, authorization)
    if ident is None:
        raise HTTPException(401, "invalid or missing credentials")
    if not ident.is_admin:
        raise HTTPException(403, "admin role required")
    request.state.identity = ident
    return ident
