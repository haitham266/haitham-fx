"""Trend-following signal engine: ATR-smoothed bands around short SMAs of the
highs and lows.

Concept (original implementation, written for this project):
    band half-width = SMA(ATR(200), 200) * 0.8     (ATR is Wilder-smoothed true range)
    upper band      = SMA(high, length) + half-width
    lower band      = SMA(low,  length) - half-width
A close crossing above the upper band starts an uptrend; a close crossing below the
lower band starts a downtrend. On each trend flip (from an established opposite trend):
    entry   = signal bar close
    stop    = opposite band at the signal bar
    targets = close +/- half-width * (5 + t, 10 + 2t, 15 + 3t), t a small integer offset
Hit accounting: from the bar after the signal, a target or stop counts as hit once a
candle's [low, high] range contains its level; evaluation runs until the next flip.

Everything here is causal and I/O-free, like the rest of the engine package.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import indicators as ind
from .models import Candles, Direction


@dataclass(frozen=True)
class TrendTargetsConfig:
    trend_length: int = 10      # SMA length for the high/low bands
    set_targets: int = 0        # target spacing offset (t)
    atr_len: int = 200
    atr_smooth: int = 200
    atr_mult: float = 0.8

    @property
    def warmup_bars(self) -> int:
        """Bars needed before atr_value (and therefore any band) is defined."""
        return self.atr_len + self.atr_smooth - 1


@dataclass
class SignalEvaluation:
    """One trend-flip signal with its levels, evaluated through the end of the series."""
    index: int                       # bar index of the signal
    time: int                        # epoch seconds of the signal bar
    direction: Direction
    entry: float                     # signal bar close
    stop: float                      # opposite band at the signal bar
    targets: tuple[float, float, float]
    atr_value: float
    age_bars: int = 0                # bars between the signal and the series end
    targets_hit: list[bool] = field(default_factory=lambda: [False, False, False])
    stop_hit: bool = False

    @property
    def live(self) -> bool:
        return not self.stop_hit and not all(self.targets_hit)


@dataclass
class TrendResult:
    trend: bool | None               # True up, False down, None not yet established
    trend_value: float               # trailing band value at the last bar (nan if no trend)
    atr_value: float                 # atr_value at the last bar (nan while warming up)
    sma_high: float
    sma_low: float
    signals: list[SignalEvaluation]
    trend_path: list = field(default_factory=list)   # per-bar trend (None/True/False)
    upper_path: list = field(default_factory=list)
    lower_path: list = field(default_factory=list)

    @property
    def direction(self) -> Direction | None:
        if self.trend is None:
            return None
        return Direction.BUY if self.trend else Direction.SELL

    @property
    def last_signal(self) -> SignalEvaluation | None:
        return self.signals[-1] if self.signals else None


def _sma(values: np.ndarray, period: int) -> np.ndarray:
    """Plain simple moving average, NaN until `period` non-NaN values exist."""
    v = np.asarray(values, dtype=float)
    out = np.full(len(v), np.nan)
    if period <= 0 or len(v) < period:
        return out
    ok = ~np.isnan(v)
    csum = np.cumsum(np.insert(np.where(ok, v, 0.0), 0, 0.0))
    cnt = np.cumsum(np.insert(ok.astype(int), 0, 0))
    total = csum[period:] - csum[:-period]
    have = cnt[period:] - cnt[:-period]
    out[period - 1:] = np.where(have == period, total / period, np.nan)
    return out


def compute(c: Candles, cfg: TrendTargetsConfig | None = None) -> TrendResult:
    """Run the indicator over completed candles. Causal: value at bar i uses bars 0..i only."""
    cfg = cfg or TrendTargetsConfig()
    n = len(c)
    nan = float("nan")
    if n == 0:
        return TrendResult(None, nan, nan, nan, nan, [], [])

    atr_raw = ind.atr(c.high, c.low, c.close, cfg.atr_len)          # Wilder-smoothed TR
    atr_value = _sma(atr_raw, cfg.atr_smooth) * cfg.atr_mult        # NaN while warming up
    sma_high = _sma(c.high, cfg.trend_length) + atr_value
    sma_low = _sma(c.low, cfg.trend_length) - atr_value

    # trend state per bar; a signal is a flip from an established opposite trend
    # (the very first trend establishment in the series is not a signal)
    trend: list[bool | None] = [None] * n
    cur: bool | None = None
    signal_bars: list[tuple[int, bool]] = []
    for i in range(n):
        sh, sl = sma_high[i], sma_low[i]
        if sh == sh and sl == sl and i > 0 and sma_high[i - 1] == sma_high[i - 1] \
                and sma_low[i - 1] == sma_low[i - 1]:
            if c.close[i] > sh and c.close[i - 1] <= sma_high[i - 1]:
                if cur is False:
                    signal_bars.append((i, True))
                cur = True
            elif c.close[i] < sl and c.close[i - 1] >= sma_low[i - 1]:
                if cur is True:
                    signal_bars.append((i, False))
                cur = False
        trend[i] = cur

    signals: list[SignalEvaluation] = []
    for idx, (i, up) in enumerate(signal_bars):
        d = Direction.BUY if up else Direction.SELL
        mult = atr_value[i] * (1 if up else -1)
        t = cfg.set_targets
        entry = float(c.close[i])
        sig = SignalEvaluation(
            index=i, time=int(c.time[i].astype("int64")), direction=d,
            entry=entry,
            stop=float(sma_low[i] if up else sma_high[i]),
            targets=(entry + mult * (5 + t), entry + mult * (10 + 2 * t), entry + mult * (15 + 3 * t)),
            atr_value=float(atr_value[i]),
        )
        # Hit accounting: from the bar after the signal until the next flip (or series
        # end), a level is hit once a candle's [low, high] range contains it.
        end = signal_bars[idx + 1][0] if idx + 1 < len(signal_bars) else n
        for j in range(i + 1, end):
            hi, lo = float(c.high[j]), float(c.low[j])
            for k, tp in enumerate(sig.targets):
                if not sig.targets_hit[k] and lo <= tp <= hi:
                    sig.targets_hit[k] = True
            if not sig.stop_hit and lo <= sig.stop <= hi:
                sig.stop_hit = True
        sig.age_bars = (n - 1) - i
        signals.append(sig)

    last_trend = trend[-1]
    if last_trend is None:
        trend_value = nan
    else:
        trend_value = float(sma_low[-1] if last_trend else sma_high[-1])
    return TrendResult(last_trend, trend_value, float(atr_value[-1]),
                       float(sma_high[-1]), float(sma_low[-1]), signals, trend,
                       sma_high.tolist(), sma_low.tolist())
