"""Offline admin bootstrap CLI tests (`python -m app.cli make-admin`)."""
import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from app import cli  # noqa: E402
from app.config import Settings  # noqa: E402
from tests.dbutil import new_target  # noqa: E402
from app.main import create_app  # noqa: E402
from app.state import AppState  # noqa: E402


@pytest.fixture
def db_path():
    """Name kept for the tests below; it is the env (DATABASE_URL or DATABASE_PATH) of a fresh db."""
    return new_target()


@pytest.fixture
def client(db_path):
    db, _env = db_path
    cfg = Settings()
    cfg.app_api_token = "test-token"
    cfg.enable_scheduler = False
    st = AppState(cfg, db=db, providers=[])
    with TestClient(create_app(cfg, st)) as c:
        yield c


def run_cli(monkeypatch, db_path, *argv):
    _db, env = db_path
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return cli.main(list(argv))


def test_make_admin_promotes_existing_user(monkeypatch, capsys, client, db_path):
    r = client.post("/api/auth/register", json={"email": "user@example.com", "password": "password123"})
    assert r.status_code == 201 and r.json()["user"]["role"] == "user"
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    assert run_cli(monkeypatch, db_path, "make-admin", "  User@Example.com ") == 0
    out = capsys.readouterr().out
    assert "promoted" in out and "user@example.com" in out

    # role change applies to the already-issued session token (no re-login needed)
    r = client.get("/api/auth/me", headers=h)
    assert r.json()["role"] == "admin"
    assert client.put("/api/app/version", json={
        "version_code": 1, "version_name": "1.0.0", "apk_url": "https://example.com/a.apk",
        "sha256": "a" * 64, "min_supported_code": 1}, headers=h).status_code == 200


def test_make_admin_rejects_unregistered_email(monkeypatch, capsys, client, db_path):
    assert run_cli(monkeypatch, db_path, "make-admin", "ghost@example.com") == 1
    err = capsys.readouterr().err
    assert "no registered user" in err and "ghost@example.com" in err


def test_make_admin_rejects_invalid_email(monkeypatch, capsys, client, db_path):
    assert run_cli(monkeypatch, db_path, "make-admin", "not-an-email") == 2
    assert "not a valid email" in capsys.readouterr().err


def test_make_admin_is_idempotent(monkeypatch, capsys, client, db_path):
    client.post("/api/auth/register", json={"email": "user@example.com", "password": "password123"})
    assert run_cli(monkeypatch, db_path, "make-admin", "user@example.com") == 0
    assert run_cli(monkeypatch, db_path, "make-admin", "user@example.com") == 0
    assert "already admin" in capsys.readouterr().out


def test_cli_module_entrypoint_help():
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    assert e.value.code == 0
