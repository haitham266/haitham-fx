import numpy as np
import pandas as pd

from app.engine import indicators as ind
from tests.conftest import make_candles, trend_path


def test_ema_constant_series_equals_constant():
    v = np.full(50, 3.5)
    e = ind.ema(v, 20)
    assert np.isnan(e[18]) and e[19] == 3.5 and np.allclose(e[19:], 3.5)


def test_ema_matches_pandas_after_seed():
    v = trend_path(300)
    e = ind.ema(v, 20)
    s = pd.Series(v)
    seeded = s.copy()
    seeded.iloc[:20] = np.nan
    seeded.iloc[19] = s.iloc[:20].mean()
    ref = seeded.ewm(span=20, adjust=False, ignore_na=True).mean().to_numpy()
    assert np.allclose(e[19:], ref[19:])


def test_rsi_bounds_and_extremes():
    up = np.arange(1, 60, dtype=float)
    assert ind.rsi(up)[-1] == 100.0
    down = up[::-1].copy()
    assert ind.rsi(down)[-1] == 0.0
    r = ind.rsi(trend_path(400))
    valid = r[~np.isnan(r)]
    assert valid.min() >= 0 and valid.max() <= 100


def test_rsi_matches_wilder_reference():
    v = trend_path(200, seed=3)
    d = np.diff(v)
    g, l = np.clip(d, 0, None), np.clip(-d, 0, None)
    ag, al = g[:14].mean(), l[:14].mean()
    for i in range(14, len(d)):
        ag = (ag * 13 + g[i]) / 14
        al = (al * 13 + l[i]) / 14
    assert abs(ind.rsi(v)[-1] - (100 - 100 / (1 + ag / al))) < 1e-9


def test_atr_of_fixed_range():
    n = 60
    c = np.full(n, 10.0)
    atr = ind.atr(c + 1, c - 1, c)
    assert np.isclose(atr[-1], 2.0)


def test_macd_histogram_is_line_minus_signal():
    line, sig, hist = ind.macd(trend_path(200))
    ok = ~np.isnan(sig)
    assert ok.sum() > 100
    assert np.allclose(hist[ok], (line - sig)[ok])


def test_vwap_none_without_volume_and_resets_daily():
    c = make_candles(trend_path(60), step=3600)
    v = ind.session_vwap(c.time, c.high, c.low, c.close, np.zeros(60))
    assert np.isnan(v).all()
    v2 = ind.session_vwap(c.time, c.high, c.low, c.close, np.ones(60))
    day = c.time.astype("datetime64[D]")
    first_of_day = np.where(day[1:] != day[:-1])[0] + 1
    i = first_of_day[0]
    tp = (c.high[i] + c.low[i] + c.close[i]) / 3
    assert np.isclose(v2[i], tp)


def test_indicators_are_causal():
    v = trend_path(300)
    for f in (lambda x: ind.ema(x, 50), ind.rsi, lambda x: ind.macd(x)[2]):
        full, part = f(v), f(v[:200])
        assert np.allclose(full[:200], part, equal_nan=True)
