"""API tests (run in CI where FastAPI + httpx are installed)."""
import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from tests.dbutil import new_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.state import AppState  # noqa: E402


@pytest.fixture
def client():
    cfg = Settings()
    cfg.app_api_token = "test-token"
    cfg.enable_scheduler = False
    st = AppState(cfg, db=new_db(), providers=[])
    with TestClient(create_app(cfg, st)) as c:
        c.headers.update({"X-API-Key": "test-token"})
        yield c


def test_auth_required(client):
    r = client.get("/api/assets", headers={"X-API-Key": "wrong"})
    assert r.status_code == 401


def test_health_is_public(client):
    r = client.get("/api/health", headers={})
    assert r.status_code == 200 and "disabled" in r.json()["execution"]


def test_assets_crud(client):
    r = client.get("/api/assets")
    assert {a["symbol"] for a in r.json()["assets"]} >= {"XAUUSD", "EURUSD", "NAS100"}
    r = client.put("/api/assets", json={"symbol": "eur/chf", "contract_size": 100000, "tick_size": 0.00001,
                                        "pip_size": 0.0001, "quote_currency": "chf",
                                        "provider_symbols": {"oanda": "EUR_CHF"}})
    assert r.status_code == 200 and r.json()["symbol"] == "EURCHF" and r.json()["quote_currency"] == "CHF"
    r = client.put("/api/assets", json={"symbol": "EURCHF", "timeframes": ["H2"]})
    assert r.status_code == 400
    r = client.put("/api/assets", json={"symbol": "XAUUSD", "favorite": True, "enabled": False})
    assert r.json()["favorite"] is True and r.json()["enabled"] is False
    assert client.delete("/api/assets/EURCHF").status_code == 200
    assert client.delete("/api/assets/EURCHF").status_code == 404


def test_strategies_listed(client):
    r = client.get("/api/strategies")
    assert r.status_code == 200
    methods = {m["key"]: m for m in r.json()["methods"]}
    assert "trend_targets" in methods and methods["trend_targets"]["enabled"]
    assert methods["trend_targets"]["name"] == "Haitham Target Trend"
    assert methods["trend_targets"]["params"] == {"trend_length": 10, "set_targets": 0}
    assert "smc_zones" in methods and not methods["smc_zones"]["enabled"]


def test_settings_patch(client):
    r = client.patch("/api/settings", json={"risk": {"risk_per_trade": 100}})
    assert r.json()["risk"]["risk_per_trade"] == 100
    assert client.patch("/api/settings", json={"risk": {"x": 1}}).status_code == 400
    assert client.patch("/api/settings", json={"management": {"partials": [0.5, 0.2]}}).status_code == 400


def test_risk_calc_gold(client):
    r = client.post("/api/risk/calc", json={"symbol": "XAUUSD", "direction": "BUY",
                                            "entry": 3932.68, "stop_loss": 3898.96})
    body = r.json()
    assert r.status_code == 200 and body["lots"] == 0.02 and body["risk_amount"] == 67.44
    assert any("غير مؤكدة" in w for w in body["warnings"])
    r = client.post("/api/risk/calc", json={"symbol": "XAUUSD", "direction": "SELL",
                                            "entry": 3932.68, "stop_loss": 3898.96})
    assert r.status_code == 400


def test_risk_calc_jpy_without_price_source_is_503(client):
    r = client.post("/api/risk/calc", json={"symbol": "USDJPY", "direction": "BUY", "entry": 150, "stop_loss": 149.7})
    assert r.status_code == 503


def test_empty_states(client):
    assert client.get("/api/opportunities").json() == []
    assert client.get("/api/reports/latest").status_code == 404
    d = client.get("/api/dashboard").json()
    assert d["today"]["total"] == 0 and d["strongest"] is None
    assert client.get("/api/candles/XAUUSD?tf=H1").status_code == 503
    assert client.get("/api/notifications").json() == []


def test_journal_flow(client):
    jid = client.post("/api/journal", json={"symbol": "xauusd", "direction": "BUY", "lots": 0.02, "entry": 1,
                                            "stop_loss": 0.5, "risk_amount": 70}).json()["id"]
    assert client.get("/api/journal?open_only=true").json()[0]["id"] == jid
    assert client.post(f"/api/journal/{jid}/close", json={"pnl": -70}).status_code == 200
    assert client.post(f"/api/journal/{jid}/close", json={"pnl": -70}).status_code == 404


def test_macro_and_ai_without_keys(client):
    m = client.get("/api/macro").json()
    assert m["configured"]["claude"] in (True, False) and "session" in m
    r = client.get("/api/ai/brief?symbol=XAUUSD")
    assert r.status_code == 404


def test_signal_chart_saved_and_unavailable(client):
    from tests.services.test_signal_chart import fixture
    from app.services.signal_chart import snapshot
    from app.db import repo
    c,res,sig,o,cfg=fixture()
    db=client.app.state.app.db
    sid=repo.insert_signal(db,o)
    assert client.get(f'/api/opportunities/{sid}/chart').json()=={'available':False,'reason':'snapshot_unavailable'}
    assert client.get('/api/opportunities/999999/chart').status_code==404
    o.setup_key+=':another'
    saved=snapshot(fixture()[3],c,cfg)
    sid2=repo.insert_signal(db,o,saved)
    response=client.get(f'/api/opportunities/{sid2}/chart').json()
    assert response['available'] and response['signal_time']==sig.time
    assert response['candles']==saved['candles']
    assert 'chart_snapshot' not in str(client.get('/api/opportunities').json())
    assert client.get(f'/api/opportunities/{sid2}/chart',headers={'X-API-Key':'wrong'}).status_code==401


def test_current_setups_separate_from_recommendations(client):
    from app.db import repo
    from tests.services.test_signal_chart import fixture,NOW
    from app.services.signal_chart import current_setup
    c,res,sig,o,cfg=fixture()
    db=client.app.state.app.db
    assert client.get('/api/current-setups').json()['setups']==[]
    setup=current_setup(c,cfg,NOW,'TEST FIXTURE')
    setup['chart']['timeframe']='M15'
    repo.save_analysis(db,'XAUUSD',{'current_setups':{'M15':setup}},NOW)
    response=client.get('/api/current-setups').json()
    assert response['setups'][0]['timeframe']=='M15'
    assert response['setups'][0]['signal_time']==sig.time
    assert repo.list_signals(db)==[]
    assert client.get('/api/notifications').json()==[]
    assert client.get('/api/current-setups',headers={'X-API-Key':'wrong'}).status_code==401


def test_iron_stops_contract_and_auth(client):
    path='/api/strategy-providers/haitham_iron_stops/current'
    assert client.get(path,headers={'X-API-Key':'wrong'}).status_code==401
    result=client.get(path)
    assert result.status_code==200
    body=result.json()
    assert body['provider_id']=='haitham_iron_stops'
    assert body['strategy_timeframe']=='M15_M30' and body['symbol']=='XAUUSD'
    assert body['state']=='data_unavailable' and body['signal'] is None
    assert client.get('/api/strategy-providers').status_code==200
