"""Auth + app-version API tests (run in CI where FastAPI + httpx are installed)."""
import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from tests.dbutil import new_db, new_target, reopen  # noqa: E402
from app.main import create_app  # noqa: E402
from app.state import AppState  # noqa: E402

OWNER_EMAIL = "boss@example.com"
RELEASE = {"version_code": 12, "version_name": "1.2.0",
           "apk_url": "https://example.com/apk/app-1.2.0.apk",
           "sha256": "a" * 64, "min_supported_code": 10}


BOOTSTRAP_TOKEN = "launch-secret-123"


def make_client(bootstrap_token=None, db=None):
    cfg = Settings()
    cfg.app_api_token = "test-token"
    cfg.enable_scheduler = False
    cfg.admin_bootstrap_token = bootstrap_token
    st = AppState(cfg, db=db or new_db(), providers=[])
    return TestClient(create_app(cfg, st))


@pytest.fixture
def client():
    with make_client() as c:
        yield c


def register(client, email="user@example.com", password="password123"):
    return client.post("/api/auth/register", json={"email": email, "password": password})


def bearer(resp):
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


# ------------------------------------------------------------------ register / login
def test_register_returns_token_and_user_role(client):
    r = register(client, "User@Example.com ")
    assert r.status_code == 201
    body = r.json()
    assert body["token_type"] == "bearer" and body["expires_in"] > 0 and body["access_token"]
    assert body["user"]["email"] == "user@example.com"  # normalized lowercase
    assert body["user"]["role"] == "user"
    # token authenticates existing routes
    h = bearer(r)
    r = client.get("/api/assets", headers=h)
    assert r.status_code == 200 and "assets" in r.json()
    r = client.get("/api/auth/me", headers=h)
    assert r.json()["email"] == "user@example.com" and r.json()["role"] == "user"


def test_register_validation(client):
    assert register(client, "not-an-email").status_code == 400
    assert register(client, "a@b.co", "short").status_code == 400
    assert register(client).status_code == 201
    assert register(client).status_code == 409  # duplicate
    assert client.post("/api/auth/register", json={"email": "x@y.co"}).status_code == 422


def test_login(client):
    register(client)
    r = client.post("/api/auth/login", json={"email": "user@example.com", "password": "password123"})
    assert r.status_code == 200 and r.json()["access_token"]
    assert client.post("/api/auth/login",
                       json={"email": "user@example.com", "password": "wrong-pass"}).status_code == 401
    assert client.post("/api/auth/login",
                       json={"email": "ghost@example.com", "password": "password123"}).status_code == 401


def test_logout_revokes_token(client):
    h = bearer(register(client))
    assert client.get("/api/assets", headers=h).status_code == 200
    assert client.post("/api/auth/logout", headers=h).status_code == 200
    assert client.get("/api/assets", headers=h).status_code == 401


def test_garbage_bearer_rejected(client):
    assert client.get("/api/assets", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    assert client.get("/api/assets").status_code == 401


def test_expired_token_rejected():
    with make_client() as c:
        c.app.state.app.settings.auth_token_ttl_days = 0  # tokens expire immediately
        h = bearer(register(c))
        assert c.get("/api/assets", headers=h).status_code == 401


# ------------------------------------------------------------------ roles
def test_user_role_forbidden_from_admin_routes(client):
    h = bearer(register(client))
    assert client.patch("/api/settings", json={"risk": {"capital": 1}}, headers=h).status_code == 403
    assert client.put("/api/assets", json={"symbol": "EURCHF"}, headers=h).status_code == 403
    assert client.delete("/api/assets/EURUSD", headers=h).status_code == 403
    assert client.post("/api/scan", headers=h).status_code == 403
    assert client.post("/api/reports/generate", headers=h).status_code == 403
    assert client.post("/api/ai/brief/refresh", headers=h).status_code == 403
    assert client.put("/api/app/version", json=RELEASE, headers=h).status_code == 403


def test_user_settings_are_sanitized(client):
    h = bearer(register(client))
    r = client.get("/api/settings", headers=h)
    assert r.status_code == 200
    assert set(r.json()) == {"risk", "management", "chart", "notifications"}
    assert "strategy" not in r.json() and "scan" not in r.json()


def test_registering_any_email_never_grants_admin(client):
    # security: whoever registers an address first must NOT become admin, even on a
    # fresh install (first user) and even for the server owner's own address
    h1 = bearer(register(client, OWNER_EMAIL))
    assert client.get("/api/auth/me", headers=h1).json()["role"] == "user"
    assert client.patch("/api/settings", json={"risk": {"capital": 9000}}, headers=h1).status_code == 403
    assert client.put("/api/app/version", json=RELEASE, headers=h1).status_code == 403
    h2 = bearer(register(client, "second@example.com"))
    assert client.get("/api/auth/me", headers=h2).json()["role"] == "user"


def test_legacy_api_key_is_admin(client):
    h = {"X-API-Key": "test-token"}
    assert client.patch("/api/settings", json={"risk": {"capital": 5000}}, headers=h).status_code == 200
    assert "strategy" in client.get("/api/settings", headers=h).json()
    assert client.put("/api/app/version", json=RELEASE, headers=h).status_code == 200


# ------------------------------------------------------------------ admin bootstrap
def test_bootstrap_admin_promotes_caller():
    with make_client(bootstrap_token=BOOTSTRAP_TOKEN) as c:
        h = bearer(register(c))
        assert c.get("/api/auth/me", headers=h).json()["role"] == "user"
        r = c.post("/api/auth/bootstrap-admin", json={"bootstrap_token": BOOTSTRAP_TOKEN}, headers=h)
        assert r.status_code == 200 and r.json()["user"]["role"] == "admin"
        assert c.get("/api/auth/me", headers=h).json()["role"] == "admin"
        assert c.put("/api/app/version", json=RELEASE, headers=h).status_code == 200
        # single use: rejected from now on even while the env var is still set
        r = c.post("/api/auth/bootstrap-admin", json={"bootstrap_token": BOOTSTRAP_TOKEN}, headers=h)
        assert r.status_code == 410


def test_bootstrap_admin_rejects_wrong_token():
    with make_client(bootstrap_token=BOOTSTRAP_TOKEN) as c:
        h = bearer(register(c))
        r = c.post("/api/auth/bootstrap-admin", json={"bootstrap_token": "nope"}, headers=h)
        assert r.status_code == 403
        assert c.get("/api/auth/me", headers=h).json()["role"] == "user"


def test_bootstrap_admin_disabled_without_env(client):
    h = bearer(register(client))
    r = client.post("/api/auth/bootstrap-admin", json={"bootstrap_token": "anything"}, headers=h)
    assert r.status_code == 404
    assert client.get("/api/auth/me", headers=h).json()["role"] == "user"


def test_bootstrap_admin_requires_auth():
    with make_client(bootstrap_token=BOOTSTRAP_TOKEN) as c:
        r = c.post("/api/auth/bootstrap-admin", json={"bootstrap_token": BOOTSTRAP_TOKEN})
        assert r.status_code == 401


def test_bootstrap_admin_only_promotes_the_caller():
    with make_client(bootstrap_token=BOOTSTRAP_TOKEN) as c:
        h1 = bearer(register(c, "first@example.com"))
        h2 = bearer(register(c, "second@example.com"))
        c.post("/api/auth/bootstrap-admin", json={"bootstrap_token": BOOTSTRAP_TOKEN}, headers=h1)
        assert c.get("/api/auth/me", headers=h1).json()["role"] == "admin"
        assert c.get("/api/auth/me", headers=h2).json()["role"] == "user"


def test_bootstrap_admin_legacy_api_key_already_admin():
    with make_client(bootstrap_token=BOOTSTRAP_TOKEN) as c:
        r = c.post("/api/auth/bootstrap-admin", json={"bootstrap_token": BOOTSTRAP_TOKEN},
                   headers={"X-API-Key": "test-token"})
        assert r.status_code == 200 and r.json()["role"] == "admin"


def boot(c, h, token=BOOTSTRAP_TOKEN):
    return c.post("/api/auth/bootstrap-admin", json={"bootstrap_token": token}, headers=h)


def test_bootstrap_marker_is_durable_across_restart_and_blocks_other_accounts():
    db, env = new_target()
    with make_client(BOOTSTRAP_TOKEN, db=db) as c:
        h1 = bearer(register(c, "first@example.com"))
        h2 = bearer(register(c, "second@example.com"))
        assert boot(c, h1).status_code == 200
    # "restart": new app process, same database, the env token is still set
    with make_client(BOOTSTRAP_TOKEN, db=reopen(env)) as c:
        h2 = bearer(c.post("/api/auth/login", json={"email": "second@example.com", "password": "password123"}))
        assert boot(c, h2).status_code == 410
        assert c.get("/api/auth/me", headers=h2).json()["role"] == "user"
        h3 = bearer(register(c, "third@example.com"))
        assert boot(c, h3).status_code == 410
        assert c.get("/api/auth/me", headers=h3).json()["role"] == "user"


def test_bootstrap_wrong_token_and_api_key_do_not_consume_marker():
    with make_client(bootstrap_token=BOOTSTRAP_TOKEN) as c:
        h = bearer(register(c))
        assert boot(c, h, "nope").status_code == 403
        assert boot(c, {"X-API-Key": "test-token"}).status_code == 200  # legacy key, no promotion
        assert boot(c, h).status_code == 200  # marker still unclaimed
        assert c.get("/api/auth/me", headers=h).json()["role"] == "admin"


def test_bootstrap_concurrent_calls_promote_exactly_one_account():
    import concurrent.futures as cf
    with make_client(bootstrap_token=BOOTSTRAP_TOKEN) as c:
        hs = [bearer(register(c, f"u{i}@example.com")) for i in range(6)]
        with cf.ThreadPoolExecutor(6) as ex:
            codes = list(ex.map(lambda h: boot(c, h).status_code, hs))
        assert sorted(codes) == [200] + [410] * 5
        roles = [c.get("/api/auth/me", headers=h).json()["role"] for h in hs]
        assert roles.count("admin") == 1


def test_register_duplicate_email_is_409(client):
    assert register(client).status_code == 201
    assert register(client, "USER@example.com").status_code == 409


# ------------------------------------------------------------------ app version
def test_version_is_public_and_zero_before_first_release(client):
    r = client.get("/api/app/version")  # no credentials at all
    assert r.status_code == 200
    assert r.json() == {"version_code": 0, "version_name": "", "apk_url": "",
                        "sha256": "", "min_supported_code": 0}


def test_version_put_validation(client):
    h = {"X-API-Key": "test-token"}
    bad_sha = {**RELEASE, "sha256": "xyz"}
    assert client.put("/api/app/version", json=bad_sha, headers=h).status_code == 400
    bad_min = {**RELEASE, "min_supported_code": 99}
    assert client.put("/api/app/version", json=bad_min, headers=h).status_code == 400
    bad_url = {**RELEASE, "apk_url": "ftp://example.com/a.apk"}
    assert client.put("/api/app/version", json=bad_url, headers=h).status_code == 400
    bad_code = {**RELEASE, "version_code": 0}
    assert client.put("/api/app/version", json=bad_code, headers=h).status_code == 400


def test_version_roundtrip(client):
    h = {"X-API-Key": "test-token"}
    r = client.put("/api/app/version", json=RELEASE, headers=h)
    assert r.status_code == 200 and "updated_at" in r.json()
    got = client.get("/api/app/version").json()
    assert got["version_code"] == 12 and got["version_name"] == "1.2.0"
    assert got["apk_url"] == RELEASE["apk_url"] and got["sha256"] == "a" * 64
    assert got["min_supported_code"] == 10
