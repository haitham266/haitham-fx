"""Single-use password reset codes with durable throttling and HTTPS email delivery."""
from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone


from ..db.database import iso
from . import auth

log = logging.getLogger(__name__)


def digest(email: str, code: str) -> str:
    return hashlib.sha256((email + ":" + code).encode()).hexdigest()


def reserve_request(db, email: str, ip: str) -> bool:
    now = datetime.now(timezone.utc)
    # Fixed windows and cooldowns are server-side and survive process restarts.
    email_key = "email:" + hashlib.sha256(email.encode()).hexdigest()
    ip_key = "ip:" + hashlib.sha256(ip.encode()).hexdigest()
    with db.tx() as conn:
        conn.execute("DELETE FROM password_reset_limits WHERE window_start < ?", (iso(now - timedelta(hours=2)),))
        for key, maximum in ((email_key, 3), (ip_key, 10)):
            row = conn.execute("SELECT * FROM password_reset_limits WHERE key=?", (key,)).fetchone()
            if row and row["window_start"] > iso(now - timedelta(hours=1)) and row["count"] >= maximum:
                return False
        for key in (email_key, ip_key):
            row = conn.execute("SELECT * FROM password_reset_limits WHERE key=?", (key,)).fetchone()
            if not row or row["window_start"] <= iso(now - timedelta(hours=1)):
                conn.execute("INSERT INTO password_reset_limits(key,window_start,count) VALUES (?,?,1) "
                             "ON CONFLICT(key) DO UPDATE SET window_start=excluded.window_start, count=1", (key, iso(now)))
            else:
                conn.execute("UPDATE password_reset_limits SET count=count+1 WHERE key=?", (key,))
    return True


def deliver_code(st, email: str) -> None:
    """Background task. Never exposes whether the email exists or provider rejected it."""
    cfg = st.settings
    if not (cfg.reset_email_api_key or cfg.brevo_api_key) or not cfg.reset_sender_email:
        log.warning("Password reset delivery is not configured")
        return
    user = st.db.one("SELECT id FROM users WHERE email=?", (email,))
    if not user:
        return
    now = datetime.now(timezone.utc)
    code = f"{secrets.randbelow(100_000_000):08d}"
    st.db.run("INSERT INTO password_resets(email,code_hash,expires_at,attempts) VALUES (?,?,?,0) "
              "ON CONFLICT(email) DO UPDATE SET code_hash=excluded.code_hash, expires_at=excluded.expires_at, attempts=0",
              (email, digest(email, code), iso(now + timedelta(minutes=15))))
    try:
        from .transactional_email import send_reset_email
        send_reset_email(cfg, email, code)
    except Exception:
        # Do not log response bodies, request headers, codes or recipient addresses.
        log.warning("Password reset email delivery failed")


def consume_code(db, email: str, code: str, new_password: str) -> bool:
    now = iso(datetime.now(timezone.utc))
    candidate = digest(email, code)
    # Compute the costly hash before transaction to avoid locking normal requests.
    password_hash = auth.hash_password(new_password)
    with db.tx() as conn:
        row = conn.execute("SELECT * FROM password_resets WHERE email=?" + db.for_update, (email,)).fetchone()
        if not row or row["expires_at"] <= now or row["attempts"] >= 5:
            return False
        if not secrets.compare_digest(candidate, row["code_hash"]):
            conn.execute("UPDATE password_resets SET attempts=attempts+1 WHERE email=?", (email,))
            return False
        user = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if not user:
            return False
        conn.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash, user["id"]))
        conn.execute("DELETE FROM auth_tokens WHERE user_id=?", (user["id"],))
        conn.execute("DELETE FROM password_resets WHERE email=?", (email,))
    return True
