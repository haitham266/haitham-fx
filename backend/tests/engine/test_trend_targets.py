"""Fidelity tests for the trend_targets engine.

Reference values come from an independent, line-by-line reimplementation of the band
math (SMA / Wilder ATR / crossover detection / target formulas) that shares no code
with the module under test, so both would have to be wrong in the same way to pass.
"""
from __future__ import annotations

import numpy as np
import pytest

from app.engine.models import Candles, Direction
from app.engine.trend_targets import TrendTargetsConfig, compute
from tests.conftest import T0, make_candles, trend_path, zigzag


# ------------------------------------------------------------------ reference
def reference_impl(c: Candles, length: int = 10, t: int = 0):
    """Independent re-derivation of the band math (simple loops, no shared code)."""
    n = len(c)
    h, l, cl = (np.asarray(x, float) for x in (c.high, c.low, c.close))
    # ta.atr(200): RMA of true range
    tr = np.empty(n)
    tr[0] = h[0] - l[0]
    for i in range(1, n):
        tr[i] = max(h[i] - l[i], abs(h[i] - cl[i - 1]), abs(l[i] - cl[i - 1]))
    atr = np.full(n, np.nan)
    if n >= 200:
        atr[199] = tr[:200].mean()
        for i in range(200, n):
            atr[i] = (atr[i - 1] * 199 + tr[i]) / 200
    # ta.sma(ta.atr(200), 200) * 0.8
    atr_value = np.full(n, np.nan)
    for i in range(n):
        win = atr[max(0, i - 199):i + 1]
        if len(win) == 200 and not np.isnan(win).any():
            atr_value[i] = win.mean() * 0.8
    def sma(x, p, i):
        return x[i - p + 1:i + 1].mean() if i >= p - 1 else np.nan
    sma_high = np.array([sma(h, length, i) + atr_value[i] for i in range(n)])
    sma_low = np.array([sma(l, length, i) - atr_value[i] for i in range(n)])
    trend = None
    signals = []
    for i in range(n):
        if i > 0 and not np.isnan(sma_high[i]) and not np.isnan(sma_high[i - 1]):
            if cl[i] > sma_high[i] and cl[i - 1] <= sma_high[i - 1]:
                if trend is False:
                    signals.append((i, True))
                trend = True
            elif cl[i] < sma_low[i] and cl[i - 1] >= sma_low[i - 1]:
                if trend is True:
                    signals.append((i, False))
                trend = False
    out = []
    for i, up in signals:
        m = atr_value[i] * (1 if up else -1)
        out.append({
            "index": i, "up": up, "entry": cl[i],
            "stop": sma_low[i] if up else sma_high[i],
            "targets": (cl[i] + m * (5 + t), cl[i] + m * (10 + 2 * t), cl[i] + m * (15 + 3 * t)),
        })
    return out


def dataset(n=900, seed=3) -> Candles:
    return make_candles(trend_path(n, drift=0.02, vol=0.9, seed=seed) + 200, wick=0.5, seed=seed)


# ------------------------------------------------------------------ tests
@pytest.mark.parametrize("seed", range(5))
def test_matches_reference_impl(seed):
    c = dataset(seed=seed)
    res = compute(c)
    ref = reference_impl(c)
    assert len(res.signals) == len(ref), "signal bars differ from the reference"
    for sig, r in zip(res.signals, ref):
        assert sig.index == r["index"]
        assert (sig.direction is Direction.BUY) == r["up"]
        assert sig.entry == pytest.approx(r["entry"], abs=1e-9)
        assert sig.stop == pytest.approx(r["stop"], abs=1e-9)
        for got, want in zip(sig.targets, r["targets"]):
            assert got == pytest.approx(want, abs=1e-9)


def test_set_targets_shifts_targets():
    c = dataset()
    base = compute(c, TrendTargetsConfig(set_targets=0))
    shifted = compute(c, TrendTargetsConfig(set_targets=2))
    assert len(base.signals) == len(shifted.signals)
    for s0, s2 in zip(base.signals, shifted.signals):
        m = s0.atr_value * (1 if s0.direction is Direction.BUY else -1)
        for k in range(3):
            assert s2.targets[k] - s0.targets[k] == pytest.approx(m * 2 * (k + 1), abs=1e-9)


def test_no_signal_before_warmup_and_first_flip_only():
    c = dataset()
    res = compute(c)
    cfg = TrendTargetsConfig()
    assert all(s.index >= cfg.warmup_bars for s in res.signals)
    # signals strictly alternate direction (first trend establishment is not a signal)
    for a, b in zip(res.signals, res.signals[1:]):
        assert a.direction is not b.direction


def _two_flip_candles(n, tail):
    """Flat 100.0 data, an established downtrend (drop to 90), then custom tail bars.
    tail: list of (high, low, close) appended after the drop, n total bars."""
    pad = n - 1 - len(tail)
    seq = [(100.5, 99.5, 100.0)] * pad + [(90.5, 89.0, 90.0)] + tail
    rows = [(T0 + i * 3600, seq[i - 1][2] if i else seq[0][2], seq[i][0], seq[i][1], seq[i][2], 1.0)
            for i in range(n)]
    return Candles.from_rows(rows)


def test_hit_tracking_excludes_signal_bar():
    """A level counts from the bar AFTER the signal, when the candle range contains it."""
    # flip up on the last bar; its own huge range must NOT count as hits
    c = _two_flip_candles(500, [(91.0, 89.5, 90.0)] * 4 + [(141.0, 100.0, 140.0)])
    res = compute(c)
    assert res.signals, "expected a signal"
    sig = res.signals[-1]
    assert sig.direction is Direction.BUY
    assert sig.targets_hit == [False, False, False]
    assert sig.stop_hit is False
    assert sig.age_bars == 0


def test_stop_and_target_hit_on_later_bars():
    c = _two_flip_candles(500, [(91.0, 89.5, 90.0)] * 2 + [(141.0, 139.0, 140.0),
                              (300.0, 10.0, 100.0), (100.5, 99.5, 100.0)])
    res = compute(c)
    sig = res.signals[-1]
    assert sig.direction is Direction.BUY
    assert sig.targets_hit == [True, True, True]
    assert sig.stop_hit is True
    assert not sig.live


def test_causal_no_lookahead():
    c = dataset(seed=9)
    cut = 700
    a = compute(c.slice(cut))
    b = compute(c)
    sa, sb = a.signals, [s for s in b.signals if s.index < cut]
    assert len(sa) == len(sb)
    for x, y in zip(sa, sb):
        assert x.index == y.index and x.entry == y.entry and x.stop == y.stop
        assert x.targets == y.targets
