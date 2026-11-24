"""Account auth (register / login / me / logout) and Android release metadata.

Self-registration is OPEN but never grants privileges: every registered account gets
role=user. The admin role is granted only to server operators, two ways:
- offline CLI on a host with shell access: `python -m app.cli make-admin <email>`
- one-time launch bootstrap: POST /api/auth/bootstrap-admin with the server-set
  ADMIN_BOOTSTRAP_TOKEN. It works exactly once: a durable database marker is consumed in the
  same transaction as the promotion, and later calls get 410 even if the env token stays set.
"""
from __future__ import annotations

import hmac
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel

from ..db import repo
from ..services import auth as authsvc
from ..services import password_reset
from .security import _bearer_token, require_admin, require_user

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
    # Registration never elevates: admin is granted only via CLI or launch bootstrap.
    try:
        user = repo.create_user(st.db, email, authsvc.hash_password(body.password), "user")
    except repo.DuplicateEmail:
        raise HTTPException(409, "email already registered")
    return issue_token(st, user)


class BootstrapIn(BaseModel):
    bootstrap_token: str


@router.post("/auth/bootstrap-admin")
def bootstrap_admin(body: BootstrapIn, ident=Depends(require_user), st=Depends(state)):
    """One-time launch bootstrap: promote the calling user to admin when the server-set
    ADMIN_BOOTSTRAP_TOKEN matches and the durable marker is still unclaimed. Only ever promotes
    the caller, never another account."""
    expected = st.settings.admin_bootstrap_token
    if not expected:
        raise HTTPException(404, "bootstrap endpoint disabled (ADMIN_BOOTSTRAP_TOKEN not set)")
    if not hmac.compare_digest(body.bootstrap_token, expected):
        raise HTTPException(403, "invalid bootstrap token")
    if ident.user is None:  # legacy X-API-Key caller: already admin-equivalent
        return {"ok": True, "role": "admin", "note": "X-API-Key callers are already admin"}
    # Single use: the durable DB marker is claimed in the same transaction as the promotion, so
    # every later call is rejected even while ADMIN_BOOTSTRAP_TOKEN is still set in the env.
    if repo.consume_admin_bootstrap(st.db, ident.user["id"]) == "used":
        raise HTTPException(410, "bootstrap already used; promote accounts with the operator CLI")
    return {"ok": True, "user": user_out(repo.get_user_by_id(st.db, ident.user["id"]))}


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


class ResetRequest(BaseModel):
    email: str


class ResetConfirm(BaseModel):
    email: str
    code: str
    new_password: str


@router.post("/auth/forgot-password", status_code=202)
def forgot_password(body: ResetRequest, request: Request, background: BackgroundTasks, st=Depends(state)):
    email = authsvc.normalize_email(body.email)[:320]
    ip = request.client.host if request.client else "unknown"
    if password_reset.reserve_request(st.db, email, ip):
        background.add_task(password_reset.deliver_code, st, email)
    return {"message": "If the account exists, a reset code will be sent."}


@router.post("/auth/reset-password")
def reset_password(body: ResetConfirm, st=Depends(state)):
    if err := authsvc.validate_password(body.new_password):
        raise HTTPException(400, err)
    if len(body.code) != 8 or not body.code.isascii() or not body.code.isdigit():
        raise HTTPException(400, "invalid or expired reset code")
    if not password_reset.consume_code(st.db, authsvc.normalize_email(body.email), body.code, body.new_password):
        raise HTTPException(400, "invalid or expired reset code")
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
