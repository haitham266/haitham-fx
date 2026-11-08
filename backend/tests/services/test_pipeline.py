"""End-to-end service pipeline with an in-memory DB and a scripted test provider.
The synthetic candles exist only in tests; the app has no fake-data code path."""
import asyncio
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.db import repo
from app.db.database import Database
from app.engine.levels import resample
from app.engine.models import Candles, Timeframe
from app.engine.news import EconomicEvent
from app.providers.base import DataProvider, ProviderError
from app.services import performance, reports, scanner, signal_tracker
from app.services.market_data import DataUnavailable, MarketDataService
from app.services.notifier import queue_news_alerts
from tests.conftest import make_candles, trend_path

UTC = timezone.utc


class ScriptedProvider(DataProvider):
    name = "oanda"

    def __init__(self, m15: Candles, fail=False):
        self.m15 = m15
        self.visible = len(m15)
        self.fail = fail
        self.calls = 0

    def configured(self):
        return True

    def supports(self, tf):
        return tf in (Timeframe.M15, Timeframe.H1, Timeframe.H4, Timeframe.D1)

    def spread_of(self, sym):
        return 0.02

    async def candles(self, sym, tf, count):
        self.calls += 1
        if self.fail:
            raise ProviderError("boom")
        base = self.m15.slice(self.visible)
        return base if tf is Timeframe.M15 else resample(base, tf)


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def env():
    db = Database(":memory:")
    repo.seed_assets(db)
    for a in repo.list_assets(db):
        if a["symbol"] != "XAUUSD":
            repo.upsert_asset(db, {**a, "enabled": False})
    repo.upsert_asset(db, {**repo.get_asset(db, "XAUUSD"), "timeframes": ["D1", "H4", "H1", "M15"],
                           "setup_timeframes": ["H1"]})
    path = trend_path(6000, drift=0.012, vol=0.35, seed=2) + 2000
    m15 = make_candles(path, step=900, wick=0.3, seed=2)
    prov = ScriptedProvider(m15)
    prov.visible = 5000
    clock_now = [m15.last_time()]
    md = MarketDataService(db, [prov], clock=lambda: clock_now[0])
    return db, md, prov, m15, clock_now


def test_scan_stores_analysis_signals_and_is_idempotent(env):
    db, md, prov, m15, clock = env
    now = datetime.fromtimestamp(int(m15.time[prov.visible - 1].astype("int64")) + 900, UTC)
    clock[0] = now
    s1 = run(scanner.scan(db, md, now))
    assert s1.analysed == 1 and not s1.skipped
    a = repo.get_analysis(db, "XAUUSD")
    assert a["payload"]["timeframes"]["H1"]["trend"] in ("UP", "DOWN", "RANGE")
    n1 = len(repo.list_signals(db, limit=1000))
    run(scanner.scan(db, md, now))
    assert len(repo.list_signals(db, limit=1000)) == n1, "re-scan must not duplicate signals"
    notes = repo.notifications_after(db, 0)
    assert len({n["dedupe_key"] for n in notes}) == len(notes)


def test_tracking_walks_forward_and_records_outcomes(env):
    db, md, prov, m15, clock = env
    issued = 0
    for vis in range(3000, 5800, 96):          # scan once a day of M15 data, then track
        prov.visible = vis
        now = datetime.fromtimestamp(int(m15.time[vis - 1].astype("int64")) + 900, UTC)
        clock[0] = now
        md._cache.clear()
        run(scanner.scan(db, md, now))
        run(signal_tracker.track_all(db, md, now))
    sigs = repo.list_signals(db, limit=1000, order="time")
    issued = len(sigs)
    assert issued > 0
    closed = [s for s in sigs if s["status"] == "CLOSED"]
    for s in closed:
        assert s["result_r"] is not None and s["filled_at"]
        assert s["result_r"] >= -1.2, "loss larger than 1R+costs means stop was not respected"
        ev = [e["kind"] for e in repo.signal_events(db, s["id"])]
        assert "FILLED" in ev
        assert ev.index("FILLED") <= min(ev.index(k) for k in ev if k in ("TP1", "STOP", "BREAKEVEN"))
        assert len(ev) == len(set(ev)), "duplicate events"
    for s in sigs:
        if s["status"] in ("CANCELLED", "EXPIRED"):
            assert s["filled_at"] is None
    perf = performance.performance(db, clock[0])
    assert perf["filled"] == len(closed)
    assert perf["win_rate"] == pytest.approx(perf["wins"] / perf["filled"] * 100, abs=0.01) if perf["filled"] else True


def test_history_is_frozen_after_issue(env):
    db, md, prov, m15, clock = env
    now = datetime.fromtimestamp(int(m15.time[prov.visible - 1].astype("int64")) + 900, UTC)
    clock[0] = now
    run(scanner.scan(db, md, now))
    sigs = repo.list_signals(db, limit=1000)
    if not sigs:
        pytest.skip("no setup on this synthetic path")
    s = sigs[0]
    payload = dict(s["payload"]); payload["score"] = {**payload["score"], "total": 1}
    repo.refresh_signal_status(db, s["setup_key"], "WATCH", 1, "C", payload)
    after = repo.get_signal(db, s["id"])
    assert (after["entry"], after["stop_loss"], after["tp1"]) == (s["entry"], s["stop_loss"], s["tp1"])


def test_provider_failure_serves_cache_flagged_stale_or_raises(env):
    db, md, prov, m15, clock = env
    asset = repo.get_asset(db, "XAUUSD")
    s = run(md.series(asset, Timeframe.H1))
    prov.fail = True
    clock[0] = clock[0] + timedelta(hours=3)
    s2 = run(md.series(asset, Timeframe.H1))
    assert s2.stale
    assert repo.provider_status(db)[0]["ok"] == 0
    md._cache.clear()
    with pytest.raises(DataUnavailable):
        run(md.series(asset, Timeframe.H1))


def test_asset_without_mapping_is_reported_not_faked(env):
    db, md, prov, m15, clock = env
    repo.upsert_asset(db, {**repo.get_asset(db, "US500"), "enabled": True,
                           "provider_symbols": {"oanda": None, "twelvedata": None, "forexcom": None}})
    s = run(scanner.scan(db, md, clock[0], ["US500"]))
    assert s.analysed == 0 and s.skipped and "US500" in s.skipped[0]


def test_news_alerts_dedup_and_report(env):
    db, md, prov, m15, clock = env
    now = datetime(2026, 11, 6, 13, 20, tzinfo=UTC)
    repo.upsert_events(db, [EconomicEvent(now + timedelta(minutes=10), "USD", "Non-Farm Payrolls", "HIGH", "test")])
    assert queue_news_alerts(db, now) == 1
    assert queue_news_alerts(db, now) == 0
    clock[0] = m15.last_time()
    run(scanner.scan(db, md, clock[0]))
    rep = run(reports.generate(db, clock[0]))
    assert rep["generator"] == "template"
    for section in ("ملخص حالة الأسواق", "اتجاه الذهب", "أفضل فرص الشراء", "أفضل فرص البيع",
                    "الأخبار المهمة", "مستويات الدعم والمقاومة", "تنتظر التأكيد", "إدارة المخاطر"):
        assert section in rep["content"]
    assert "آخر تحديث للبيانات" in rep["content"] and "oanda" in rep["content"]


def test_settings_validation():
    db = Database(":memory:")
    s = repo.update_settings(db, {"risk": {"risk_per_trade": 50}})
    assert s["risk"]["risk_per_trade"] == 50 and s["risk"]["capital"] == 50_000
    with pytest.raises(KeyError):
        repo.update_settings(db, {"risk": {"bogus": 1}})
    with pytest.raises(KeyError):
        repo.update_settings(db, {"nope": {}})
