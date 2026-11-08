"""Synthetic US Dollar Index (ICE DXY formula) from six FX pairs.

DXY = 50.14348112 × EURUSD^-0.576 × USDJPY^0.136 × GBPUSD^-0.119 × USDCAD^0.091
      × USDSEK^0.042 × USDCHF^0.036
Built from the same broker feed as the analysis, so no extra subscription is required.
The level differs slightly from ICE futures; the trend is what matters for gold.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import indicators as ind
from .models import Candles, Direction

WEIGHTS = {"EURUSD": -0.576, "USDJPY": 0.136, "GBPUSD": -0.119, "USDCAD": 0.091, "USDSEK": 0.042, "USDCHF": 0.036}
CONSTANT = 50.14348112
PAIRS = list(WEIGHTS)


def compute(series: dict[str, Candles]) -> tuple[np.ndarray, np.ndarray] | None:
    """Aligns closes on common timestamps. Returns (times, dxy) or None if a pair is missing."""
    if any(p not in series or not len(series[p]) for p in PAIRS):
        return None
    common = None
    for p in PAIRS:
        t = series[p].time.astype("int64")
        common = t if common is None else np.intersect1d(common, t)
    if common is None or len(common) < 30:
        return None
    log_dxy = np.full(len(common), np.log(CONSTANT))
    for p, w in WEIGHTS.items():
        t = series[p].time.astype("int64")
        idx = np.searchsorted(t, common)
        log_dxy += w * np.log(series[p].close[idx])
    return common, np.exp(log_dxy)


@dataclass
class DollarState:
    value: float
    change_pct_24: float      # % change over the last 24 bars
    trend: str                # UP | DOWN | FLAT
    ema20: float
    ema50: float

    def against(self, symbol: str, d: Direction) -> bool:
        """True if a strong dollar trend works against this trade (gold & XXX/USD inverse, USD/XXX direct)."""
        if self.trend == "FLAT":
            return False
        usd_up = self.trend == "UP"
        s = symbol.upper()
        inverse = s.endswith("USD") and not s.startswith("USD")   # XAUUSD, EURUSD, BTCUSD
        direct = s.startswith("USD")
        if not (inverse or direct):
            return False
        bullish_for_asset = (not usd_up) if inverse else usd_up
        return (d is Direction.BUY) != bullish_for_asset

    def to_dict(self) -> dict:
        return {"value": round(self.value, 3), "change_pct_24": round(self.change_pct_24, 3),
                "trend": self.trend, "ema20": round(self.ema20, 3), "ema50": round(self.ema50, 3)}


def state(values: np.ndarray) -> DollarState | None:
    if values is None or len(values) < 60:
        return None
    e20, e50 = ind.last(ind.ema(values, 20)), ind.last(ind.ema(values, 50))
    chg = (values[-1] / values[-25] - 1) * 100 if len(values) > 25 else 0.0
    if e20 > e50 and chg > 0.05:
        trend = "UP"
    elif e20 < e50 and chg < -0.05:
        trend = "DOWN"
    else:
        trend = "FLAT"
    return DollarState(float(values[-1]), float(chg), trend, e20, e50)
