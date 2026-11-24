from datetime import datetime, timedelta, timezone

from app.db.database import Database, iso
from app.db import repo
from app.services import auth, password_reset


def account(db):
    return repo.create_user(db, "test@example.com", auth.hash_password("original-password"), "user")


def test_reset_single_use_revokes_sessions_and_changes_password():
    db = Database(":memory:")
    user = account(db)
    repo.insert_token(db, auth.token_hash("old-session"), user["id"], datetime.now(timezone.utc) + timedelta(days=1))
    db.run("INSERT INTO password_resets VALUES (?,?,?,0)", (user["email"], password_reset.digest(user["email"], "12345678"), iso(datetime.now(timezone.utc) + timedelta(minutes=15))))
    assert password_reset.consume_code(db, user["email"], "12345678", "new-password")
    assert auth.verify_password("new-password", repo.get_user_by_email(db, user["email"])["password_hash"])
    assert not db.q("SELECT * FROM auth_tokens")
    assert not password_reset.consume_code(db, user["email"], "12345678", "another-password")
    db.close()


def test_reset_expired_and_attempt_lockout():
    db = Database(":memory:")
    user = account(db)
    db.run("INSERT INTO password_resets VALUES (?,?,?,0)", (user["email"], password_reset.digest(user["email"], "12345678"), iso(datetime.now(timezone.utc) - timedelta(seconds=1))))
    assert not password_reset.consume_code(db, user["email"], "12345678", "new-password")
    db.run("UPDATE password_resets SET expires_at=?", (iso(datetime.now(timezone.utc) + timedelta(minutes=15)),))
    for _ in range(5):
        assert not password_reset.consume_code(db, user["email"], "00000000", "new-password")
    assert not password_reset.consume_code(db, user["email"], "12345678", "new-password")
    db.close()


def test_reset_throttles_existing_and_unknown_equally():
    db = Database(":memory:")
    for email in ("test@example.com", "missing@example.com"):
        assert [password_reset.reserve_request(db, email, "127.0.0.1") for _ in range(4)] == [True, True, True, False]
    db.close()


def test_request_api_is_neutral_and_reset_api_consumes_code(monkeypatch):
    from fastapi.testclient import TestClient
    from app.config import Settings
    from app.main import create_app
    from app.state import AppState
    cfg = Settings(enable_scheduler=False)
    db = Database(":memory:")
    st = AppState(cfg, db=db, providers=[])
    delivered = []
    monkeypatch.setattr(password_reset, "deliver_code", lambda state, email: delivered.append(email))
    with TestClient(create_app(cfg, st)) as client:
        reg = client.post("/api/auth/register", json={"email": "test@example.com", "password": "old-password"})
        old_token = reg.json()["access_token"]
        found = client.post("/api/auth/forgot-password", json={"email": "test@example.com"})
        missing = client.post("/api/auth/forgot-password", json={"email": "missing@example.com"})
        assert found.status_code == missing.status_code == 202
        assert found.json() == missing.json()
        assert delivered == ["test@example.com", "missing@example.com"]
        db.run("INSERT INTO password_resets VALUES (?,?,?,0)", ("test@example.com", password_reset.digest("test@example.com", "12345678"), iso(datetime.now(timezone.utc) + timedelta(minutes=15))))
        body = {"email": "test@example.com", "code": "12345678", "new_password": "new-password"}
        assert client.post("/api/auth/reset-password", json=body).status_code == 200
        assert client.post("/api/auth/reset-password", json=body).status_code == 400
        assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + old_token}).status_code == 401
        assert client.post("/api/auth/login", json={"email": "test@example.com", "password": "new-password"}).status_code == 200
