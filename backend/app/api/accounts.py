"""Account auth (register / login / me / logout) and Android release metadata."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..db import repo
from ..services import auth as authsvc
from .security import _bearer_token, require_admin, require_user

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


def state(request: Request):
    return request.app.state.app


def user_out(u: dict) -> dict:
    return {"id": u["id"], "email": u["email"], "role": u["role"], "created_at": u["created_at"]}


def issue_token(st, user: dict) -> dict:
    tok = authsvc.new_token()
    ttl = timedelta(days=st.settings.auth_token_ttl_days)
    repo.insert_token(st.db, authsvc.token_hash(tok), user["id"],
                      datetime.now(timezone.utc) + ttl)
    return {"access_token": tok, "token_type": "bearer",
            "expires_in": int(ttl.total_seconds()), "user": user_out(user)}


class Credentials(BaseModel):
    email: str
    password: str


@router.post("/auth/register", status_code=201)
def register(body: Credentials, st=Depends(state)):
    email = authsvc.normalize_email(body.email)
    if not authsvc.valid_email(email):
        raise HTTPException(400, "invalid email address")
    if err := authsvc.validate_password(body.password):
        raise HTTPException(400, err)
    if repo.get_user_by_email(st.db, email):
        raise HTTPException(409, "email already registered")
    if email in st.settings.admin_emails:
        role = "admin"
    elif repo.count_users(st.db) == 0 and not st.settings.admin_emails:
        # fresh install with no configured admins: first account administers the server
        role = "admin"
        log.warning("ADMIN_EMAILS not configured; first registered user becomes admin")
    else:
        role = "user"
    user = repo.create_user(st.db, email, authsvc.hash_password(body.password), role)
    return issue_token(st, user)


@router.post("/auth/login")
def login(body: Credentials, st=Depends(state)):
    user = repo.get_user_by_email(st.db, authsvc.normalize_email(body.email))
    if not user or not authsvc.verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "invalid email or password")
    return issue_token(st, user)


@router.get("/auth/me")
def me(ident=Depends(require_user)):
    if ident.user is None:  # legacy X-API-Key caller: no account row
        return {"id": None, "email": None, "role": "admin", "created_at": None}
    return user_out(ident.user)


@router.post("/auth/logout")
def logout(request: Request, ident=Depends(require_user)):
    tok = _bearer_token(request.headers.get("authorization"))
    if tok:
        repo.delete_token(request.app.state.app.db, authsvc.token_hash(tok))
    return {"ok": True}


# ------------------------------------------------------------------ app release
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class ReleaseIn(BaseModel):
    version_code: int
    version_name: str
    apk_url: str
    sha256: str
    min_supported_code: int


@router.get("/app/version")
def app_version(st=Depends(state)):
    """Public: the app checks this for in-app updates, possibly before login.
    version_code == 0 means no release has been published yet."""
    return repo.get_release(st.db)


@router.put("/app/version", dependencies=[Depends(require_admin)])
def set_app_version(body: ReleaseIn, st=Depends(state)):
    if body.version_code < 1:
        raise HTTPException(400, "version_code must be >= 1")
    if not body.version_name.strip():
        raise HTTPException(400, "version_name is required")
    if not body.apk_url.startswith(("http://", "https://")):
        raise HTTPException(400, "apk_url must be an http(s) URL")
    if not _SHA256_RE.match(body.sha256):
        raise HTTPException(400, "sha256 must be exactly 64 hex characters")
    if not 1 <= body.min_supported_code <= body.version_code:
        raise HTTPException(400, "min_supported_code must be between 1 and version_code")
    return repo.set_release(st.db, body.model_dump())
