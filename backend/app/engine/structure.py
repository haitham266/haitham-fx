"""Market structure: swing points, BOS / CHoCH, trend.

Look-ahead safety: a fractal swing at bar i needs `k` bars on its right, so it only
becomes *known* at bar i+k. Every swing carries `confirmed_at`, and breaks are only
evaluated against swings confirmed strictly before the breaking bar.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .models import Candles, Direction, Trend


@dataclass(frozen=True)
class Swing:
    index: int
    price: float
    is_high: bool
    confirmed_at: int


@dataclass(frozen=True)
class StructureBreak:
    index: int            # bar whose close broke the level
    direction: Direction  # BUY = bullish break
    level: float
    swing_index: int
    kind: str             # "BOS" or "CHoCH"


@dataclass
class StructureResult:
    swings: list[Swing]
    breaks: list[StructureBreak]
    trend: Trend
    last_high: Swing | None
    last_low: Swing | None

    @property
    def last_break(self) -> StructureBreak | None:
        return self.breaks[-1] if self.breaks else None

    def highs(self) -> list[Swing]:
        return [s for s in self.swings if s.is_high]

    def lows(self) -> list[Swing]:
        return [s for s in self.swings if not s.is_high]


def find_swings(c: Candles, k: int = 3) -> list[Swing]:
    n = len(c)
    out: list[Swing] = []
    h, l = c.high, c.low
    for i in range(k, n - k):
        lh, rh = h[i - k:i], h[i + 1:i + k + 1]
        if h[i] > lh.max() and h[i] >= rh.max():
            out.append(Swing(i, float(h[i]), True, i + k))
        ll, rl = l[i - k:i], l[i + 1:i + k + 1]
        if l[i] < ll.min() and l[i] <= rl.min():
            out.append(Swing(i, float(l[i]), False, i + k))
    out.sort(key=lambda s: (s.confirmed_at, s.index))
    return out


def analyze_structure(c: Candles, k: int = 3) -> StructureResult:
    swings = find_swings(c, k)
    breaks: list[StructureBreak] = []
    state = Trend.RANGE
    active_high: Swing | None = None
    active_low: Swing | None = None
    last_high: Swing | None = None
    last_low: Swing | None = None
    si = 0
    for i in range(len(c)):
        # register swings that became known before this bar's close
        while si < len(swings) and swings[si].confirmed_at < i:
            s = swings[si]
            if s.is_high:
                active_high, last_high = s, s
            else:
                active_low, last_low = s, s
            si += 1
        close = c.close[i]
        if active_high is not None and close > active_high.price:
            kind = "CHoCH" if state is Trend.DOWN else "BOS"
            breaks.append(StructureBreak(i, Direction.BUY, active_high.price, active_high.index, kind))
            state = Trend.UP
            active_high = None
        elif active_low is not None and close < active_low.price:
            kind = "CHoCH" if state is Trend.UP else "BOS"
            breaks.append(StructureBreak(i, Direction.SELL, active_low.price, active_low.index, kind))
            state = Trend.DOWN
            active_low = None
    # include swings confirmed exactly at the last bar for last_high/last_low reporting
    while si < len(swings):
        s = swings[si]
        if s.is_high:
            last_high = s
        else:
            last_low = s
        si += 1
    trend = _classify(swings, state)
    return StructureResult(swings, breaks, trend, last_high, last_low)


def _classify(swings: list[Swing], break_state: Trend) -> Trend:
    highs = [s for s in swings if s.is_high][-2:]
    lows = [s for s in swings if not s.is_high][-2:]
    if len(highs) == 2 and len(lows) == 2:
        hh = highs[1].price > highs[0].price
        hl = lows[1].price > lows[0].price
        lh = highs[1].price < highs[0].price
        ll = lows[1].price < lows[0].price
        if hh and hl:
            return Trend.UP
        if lh and ll:
            return Trend.DOWN
    # mixed swing sequence: defer to the most recent break of structure
    return break_state


def premium_discount(c: Candles, structure: StructureResult) -> float | None:
    """Position of last close inside the current dealing range (last swing low→high).
    0 = at range low (deep discount), 1 = at range high (premium)."""
    if not structure.last_high or not structure.last_low:
        return None
    lo, hi = structure.last_low.price, structure.last_high.price
    if hi <= lo:
        return None
    return float(np.clip((c.close[-1] - lo) / (hi - lo), -0.5, 1.5))
