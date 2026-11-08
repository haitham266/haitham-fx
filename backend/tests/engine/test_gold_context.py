from datetime import datetime, timezone

import numpy as np
import pytest

from app.engine import dxy
from app.engine.detector import MarketContext, analyze_asset
from app.engine.levels import resample
from app.engine.models import Candles, Direction, Timeframe
from app.engine.sessions import asian_range, kill_zone, near_round, round_levels, session_name
from tests.conftest import make_candles, trend_path

UTC = timezone.utc


def test_sessions_and_kill_zones():
    assert session_name(datetime(2026, 11, 9, 3, tzinfo=UTC)) == "ASIA"
    assert session_name(datetime(2026, 11, 9, 8, tzinfo=UTC)) == "LONDON"
    assert session_name(datetime(2026, 11, 9, 13, tzinfo=UTC)) == "LONDON_NY_OVERLAP"
    assert session_name(datetime(2026, 11, 9, 18, tzinfo=UTC)) == "NEW_YORK"
    assert session_name(datetime(2026, 11, 9, 22, tzinfo=UTC)) == "OFF_HOURS"
    assert kill_zone(datetime(2026, 11, 9, 8, 30, tzinfo=UTC)) == "LONDON_KZ"
    assert kill_zone(datetime(2026, 11, 9, 13, tzinfo=UTC)) == "NY_KZ"
    assert kill_zone(datetime(2026, 11, 9, 11, tzinfo=UTC)) is None


def test_asian_range_sweep_low_then_reclaim_implies_buy():
    day = datetime(2026, 11, 9, tzinfo=UTC)
    t0 = int(day.timestamp())
    rows = []
    for i in range(28):  # 00:00-07:00 in M15: range 4000-4010
        p = 4005 + 5 * np.sin(i)
        rows.append((t0 + i * 900, p, min(p + 1, 4010), max(p - 1, 4000), p))
    rows.append((t0 + 28 * 900, 4004, 4005, 3992, 3995))   # 07:00 sweep below 4000
    rows.append((t0 + 29 * 900, 3995, 4006, 3994, 4005))   # back inside
    c = Candles.from_rows(rows)
    ar = asian_range(c, datetime(2026, 11, 9, 7, 40, tzinfo=UTC))
    assert ar is not None and ar.swept_low and not ar.swept_high
    assert ar.implies() is Direction.BUY
    assert asian_range(c, datetime(2026, 11, 9, 6, tzinfo=UTC)) is None  # asia not finished


def test_round_numbers_for_gold_and_fx():
    assert 4050.0 in round_levels(4071.3)
    assert near_round(4049.2, atr=5) == 4050.0
    assert near_round(4070.0, atr=5) is None
    assert near_round(1.0848, atr=0.002) == pytest.approx(1.085)


def _fx(close):
    return make_candles(close, step=3600, wick=0.0001)


def test_synthetic_dxy_matches_formula_and_trend():
    n = 120
    eur = np.linspace(1.10, 1.05, n)       # EUR falling -> dollar up
    pairs = {"EURUSD": eur, "USDJPY": np.full(n, 150.0), "GBPUSD": np.full(n, 1.27),
             "USDCAD": np.full(n, 1.36), "USDSEK": np.full(n, 10.5), "USDCHF": np.full(n, 0.88)}
    t, v = dxy.compute({k: _fx(x) for k, x in pairs.items()})
    expected = 50.14348112 * 1.05 ** -0.576 * 150 ** 0.136 * 1.27 ** -0.119 * 1.36 ** 0.091 * 10.5 ** 0.042 * 0.88 ** 0.036
    assert v[-1] == pytest.approx(expected, rel=1e-9)
    st = dxy.state(v)
    assert st.trend == "UP"
    assert st.against("XAUUSD", Direction.BUY) and not st.against("XAUUSD", Direction.SELL)
    assert st.against("USDJPY", Direction.SELL) and not st.against("NAS100", Direction.BUY)
    assert dxy.compute({"EURUSD": _fx(eur)}) is None


def test_context_changes_fundamentals_score():
    h1 = make_candles(trend_path(800, drift=0.03, vol=0.8, seed=4) + 200, wick=0.5, seed=4)
    data = {Timeframe.H1: h1, Timeframe.H4: resample(h1, Timeframe.H4)}
    now = h1.last_time()
    base = analyze_asset("XAUUSD", data, [Timeframe.H1], [], now)
    assert base.opportunities
    d = base.opportunities[0].direction
    up = dxy.DollarState(100, 0.5, "UP", 100.2, 100.0)
    down = dxy.DollarState(100, -0.5, "DOWN", 99.8, 100.0)
    good, bad = (down, up) if d is Direction.BUY else (up, down)
    macro = {"bias": {"XAUUSD": d.value}, "notes": {"XAUUSD": ["عوائد السندات تدعم الاتجاه"]}}
    a = analyze_asset("XAUUSD", data, [Timeframe.H1], [], now, context=MarketContext(good, macro))
    b = analyze_asset("XAUUSD", data, [Timeframe.H1], [], now, context=MarketContext(bad, None))
    fa = a.opportunities[0].score.fundamentals
    fb = b.opportunities[0].score.fundamentals
    assert fa == 10 and fb < fa
    assert a.to_dict()["dollar"]["trend"] in ("UP", "DOWN")
