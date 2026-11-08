from datetime import datetime, timedelta, timezone

import numpy as np

from app.engine.freshness import is_stale, market_closed
from app.engine.levels import resample
from app.engine.liquidity import detect_sweeps, liquidity_pools
from app.engine.models import Candles, Direction, Timeframe
from app.engine.news import EconomicEvent, assess, currencies_for, infer_impact
from app.engine.structure import find_swings
from app.engine.zones import fair_value_gaps
from tests.conftest import T0, make_candles, trend_path

UTC = timezone.utc


def test_resample_drops_incomplete_bucket():
    c = make_candles(trend_path(10), step=3600, t0=T0 - T0 % 14400)  # 10 h1 bars = 2.5 H4 bars
    h4 = resample(c, Timeframe.H4)
    assert len(h4) == 2
    assert h4.open[0] == c.open[0] and h4.close[0] == c.close[3]
    assert h4.high[1] == c.high[4:8].max()
    assert len(resample(c, Timeframe.H4, include_partial=True)) == 3


def test_resample_weekly_starts_monday():
    monday = int(datetime(2026, 11, 2, tzinfo=UTC).timestamp())
    c = make_candles(trend_path(24 * 15), step=3600, t0=monday)
    w = resample(c, Timeframe.W1)
    t = w.time.astype("datetime64[s]").astype(object)
    assert all(x.weekday() == 0 for x in t) and len(w) == 2


def test_fvg_detection_and_fill():
    rows = [(T0, 10, 10.5, 9.5, 10), (T0 + 60, 10, 13, 10, 12.8), (T0 + 120, 12.8, 13.5, 11.5, 13)]
    z = fair_value_gaps(Candles.from_rows(rows))
    assert len(z) == 1 and z[0].direction is Direction.BUY
    assert (z[0].low, z[0].high) == (10.5, 11.5)
    filled = rows + [(T0 + 180, 13, 13.1, 10.4, 10.6)]
    assert fair_value_gaps(Candles.from_rows(filled)) == []


def test_equal_highs_cluster_and_sweep():
    path = [10, 11, 12, 11, 10, 11, 12, 11, 10, 9.8, 10]
    rows = [(T0 + i * 60, p, p + 0.05, p - 0.05, p) for i, p in enumerate(path)]
    rows.append((T0 + 11 * 60, 10, 12.2, 9.9, 11.5))  # wick above 12.05 highs, close back below
    c = Candles.from_rows(rows)
    sw = find_swings(c, k=2)
    pools = liquidity_pools(c.slice(len(c) - 1), sw, atr_value=1.0)
    assert any(p.side == "BSL" and p.touches == 2 for p in pools)
    sweeps = detect_sweeps(c, sw)
    assert sweeps and sweeps[-1].side == "BSL" and sweeps[-1].implies is Direction.SELL


def test_news_blackout_and_relevance():
    now = datetime(2026, 11, 6, 13, 20, tzinfo=UTC)
    nfp = EconomicEvent(datetime(2026, 11, 6, 13, 30, tzinfo=UTC), "USD", "Non-Farm Payrolls", "HIGH", "test")
    eur = EconomicEvent(datetime(2026, 11, 6, 13, 30, tzinfo=UTC), "EUR", "ECB speech", "HIGH", "test")
    assert assess("XAUUSD", [nfp], now).blackout
    assert not assess("GBPJPY", [nfp], now).blackout
    assert assess("EURGBP", [eur], now).blackout
    later = assess("XAUUSD", [nfp], now - timedelta(hours=3))
    assert not later.blackout and later.score == 3.0
    assert assess("XAUUSD", [], now).score == 10


def test_currency_mapping_and_impact_inference():
    assert currencies_for("GBPJPY") == ("GBP", "JPY")
    assert currencies_for("NAS100") == ("USD",)
    assert infer_impact("US CPI m/m", None) == "HIGH"
    assert infer_impact("Building permits", "Medium") == "MEDIUM"


def test_market_closed_and_staleness():
    sat = datetime(2026, 11, 7, 12, tzinfo=UTC)
    assert market_closed(sat, "fx") and not market_closed(sat, "crypto")
    fri_close = datetime(2026, 11, 6, 20, tzinfo=UTC)
    assert not is_stale(fri_close, Timeframe.H1, sat, "fx")
    assert is_stale(fri_close, Timeframe.H1, sat, "crypto")
    wed = datetime(2026, 11, 4, 12, tzinfo=UTC)
    assert not is_stale(wed - timedelta(hours=1), Timeframe.H1, wed)
    assert is_stale(wed - timedelta(hours=5), Timeframe.H1, wed)
    assert is_stale(None, Timeframe.H1, wed)
