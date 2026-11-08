"""Technical indicators. All functions are causal: value[i] uses data[0..i] only."""
from __future__ import annotations

import numpy as np


def ema(values: np.ndarray, period: int) -> np.ndarray:
    """Exponential moving average seeded with the SMA of the first `period` values.
    Returns NaN until enough data exists."""
    v = np.asarray(values, dtype=float)
    out = np.full(len(v), np.nan)
    if period <= 0 or len(v) < period:
        return out
    alpha = 2.0 / (period + 1)
    out[period - 1] = v[:period].mean()
    for i in range(period, len(v)):
        out[i] = alpha * v[i] + (1 - alpha) * out[i - 1]
    return out


def _wilder(values: np.ndarray, period: int, seed_start: int) -> np.ndarray:
    out = np.full(len(values), np.nan)
    end = seed_start + period
    if len(values) < end:
        return out
    out[end - 1] = values[seed_start:end].mean()
    for i in range(end, len(values)):
        out[i] = (out[i - 1] * (period - 1) + values[i]) / period
    return out


def rsi(close: np.ndarray, period: int = 14) -> np.ndarray:
    """Wilder's RSI."""
    c = np.asarray(close, dtype=float)
    out = np.full(len(c), np.nan)
    if len(c) <= period:
        return out
    d = np.diff(c, prepend=np.nan)
    gain = np.where(d > 0, d, 0.0)
    loss = np.where(d < 0, -d, 0.0)
    ag = _wilder(gain, period, 1)
    al = _wilder(loss, period, 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = ag / al
        out = 100 - 100 / (1 + rs)
    out = np.where((al == 0) & ~np.isnan(ag), 100.0, out)
    out = np.where((al == 0) & (ag == 0), 50.0, out)
    out[:period] = np.nan
    return out


def macd(close: np.ndarray, fast: int = 12, slow: int = 26, signal: int = 9):
    """Returns (macd_line, signal_line, histogram)."""
    c = np.asarray(close, dtype=float)
    line = ema(c, fast) - ema(c, slow)
    sig = np.full(len(c), np.nan)
    valid = ~np.isnan(line)
    if valid.sum() >= signal:
        first = int(np.argmax(valid))
        sig[first:] = ema(line[first:], signal)
    return line, sig, line - sig


def true_range(high, low, close) -> np.ndarray:
    h, l, c = (np.asarray(x, dtype=float) for x in (high, low, close))
    prev = np.concatenate([[np.nan], c[:-1]])
    tr = np.nanmax(np.vstack([h - l, np.abs(h - prev), np.abs(l - prev)]), axis=0)
    return tr


def atr(high, low, close, period: int = 14) -> np.ndarray:
    return _wilder(true_range(high, low, close), period, 0)


def session_vwap(time: np.ndarray, high, low, close, volume) -> np.ndarray:
    """VWAP reset at each UTC day. Returns all-NaN when volume is unavailable
    (most FX feeds only supply tick volume or none) so callers can skip it."""
    v = np.asarray(volume, dtype=float)
    out = np.full(len(v), np.nan)
    if len(v) == 0 or np.nansum(v) <= 0:
        return out
    tp = (np.asarray(high) + np.asarray(low) + np.asarray(close)) / 3.0
    day = np.asarray(time).astype("datetime64[D]")
    cum_pv = cum_v = 0.0
    for i in range(len(v)):
        if i == 0 or day[i] != day[i - 1]:
            cum_pv = cum_v = 0.0
        cum_pv += tp[i] * v[i]
        cum_v += v[i]
        out[i] = cum_pv / cum_v if cum_v > 0 else np.nan
    return out


def last(x: np.ndarray) -> float:
    return float(x[-1]) if len(x) else float("nan")
