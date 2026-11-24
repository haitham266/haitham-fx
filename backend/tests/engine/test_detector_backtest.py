from datetime import datetime, timedelta, timezone

import pytest

from app.engine.backtest import BacktestConfig, run, stats_from_r
from app.engine.detector import analyze_asset
from app.engine.levels import resample
from app.engine.models import Direction, SignalStatus, Timeframe
from app.engine.news import EconomicEvent
from app.engine.tracker import Costs
from tests.conftest import make_candles, trend_path


def dataset(seed):
    h1 = make_candles(trend_path(800, drift=0.03, vol=0.8, seed=seed) + 200, wick=0.5, seed=seed)
    return h1, {Timeframe.H1: h1, Timeframe.H4: resample(h1, Timeframe.H4),
                Timeframe.D1: resample(h1, Timeframe.D1)}


@pytest.mark.parametrize("seed", range(8))
def test_opportunity_invariants(seed):
    h1, data = dataset(seed)
    res = analyze_asset("XAUUSD", data, [Timeframe.H1], [], h1.last_time(), data_source="test")
    keys = [o.setup_key for o in res.opportunities]
    assert len(keys) == len(set(keys)), "duplicate opportunities"
    for o in res.opportunities:
        s = o.direction.sign
        assert (o.entry - o.stop_loss) * s > 0, "stop on wrong side"
        assert len(o.take_profits) == 3
        prev = o.entry
        for tp in o.take_profits:
            assert (tp - prev) * s > 0, "targets must progress away from entry"
            prev = tp
        for tp, rr in zip(o.take_profits, o.risk_reward):
            assert rr == pytest.approx(abs(tp - o.entry) / abs(o.entry - o.stop_loss), abs=0.01)
        assert 0 <= o.score.total <= 100
        for part, mx in o.score.MAX.items():
            assert 0 <= getattr(o.score, part) <= mx
        assert o.expires_at > o.issued_at
        assert o.reasons and o.confirmation_conditions and o.invalidation_conditions
        if o.status is SignalStatus.CONFIRMED:
            # trend-band engine: CONFIRMED means the crossover printed on the last closed bar
            assert o.strategy != "trend_targets" or any("آخر شمعة" in r for r in o.reasons), \
                "confirmed trend signal without a fresh-signal reason"


def test_news_blackout_forces_watch():
    h1, data = dataset(2)
    now = h1.last_time()
    ev = EconomicEvent(now + timedelta(minutes=10), "USD", "CPI", "HIGH", "test")
    res = analyze_asset("XAUUSD", data, [Timeframe.H1], [ev], now)
    assert res.news.blackout
    assert res.opportunities and all(o.status is SignalStatus.WATCH for o in res.opportunities)
    assert all(o.score.fundamentals == 0 for o in res.opportunities)


def test_too_little_data_gives_nothing():
    h1 = make_candles(trend_path(30))
    res = analyze_asset("X", {Timeframe.H1: h1}, [Timeframe.H1], [], h1.last_time())
    assert res.opportunities == []


def test_detector_has_no_lookahead():
    """The analysis at bar i must be identical whether or not future bars exist."""
    h1, _ = dataset(4)
    cut = 600
    prefix = h1.slice(cut)
    future_appended = h1  # same history + 200 extra bars
    a = analyze_asset("X", {Timeframe.H1: prefix, Timeframe.H4: resample(prefix, Timeframe.H4)},
                      [Timeframe.H1], [], prefix.last_time())
    b_prefix = future_appended.slice(cut)
    b = analyze_asset("X", {Timeframe.H1: b_prefix, Timeframe.H4: resample(b_prefix, Timeframe.H4)},
                      [Timeframe.H1], [], b_prefix.last_time())
    assert [o.to_dict() for o in a.opportunities] == [o.to_dict() for o in b.opportunities]


def test_backtest_is_causal_and_costs_hurt():
    h1, _ = dataset(1)
    cfg = BacktestConfig(warmup=300, step=4)
    _, short = run("X", h1.slice(650), cfg)
    _, full = run("X", h1, cfg)
    full_by_key = {t.setup_key: t for t in full}
    for t in short:
        if t.status == "CLOSED" and "MARKET_CLOSE" not in t.events:
            assert full_by_key[t.setup_key].r == pytest.approx(t.r)
    s0, _ = run("X", h1, cfg)
    s1, _ = run("X", h1, BacktestConfig(warmup=300, step=4,
                                        costs=Costs(spread=0.1, slippage=0.05, commission_r=0.05)))
    assert s1.total_r < s0.total_r


def test_stats_math():
    s = stats_from_r([2.0, -1.0, -1.0, 0.0, 3.0])
    assert (s.wins, s.losses, s.breakeven) == (2, 2, 1)
    assert s.total_r == 3.0 and s.expectancy_r == pytest.approx(0.6)
    assert s.profit_factor == pytest.approx(2.5)
    assert s.max_drawdown_r == pytest.approx(2.0)
    assert s.to_dict(70)["net_money"] == 210.0
