"""Liquidity pools (equal highs/lows, untaken swing points) and liquidity sweeps."""
from __future__ import annotations

from dataclasses import dataclass

from .models import Candles, Direction
from .structure import Swing


@dataclass(frozen=True)
class LiquidityPool:
    price: float
    side: str            # "BSL" (buy-side, above highs) or "SSL" (sell-side, below lows)
    touches: int         # number of swings in the cluster (>=2 means equal highs/lows)
    last_index: int


@dataclass(frozen=True)
class Sweep:
    index: int
    level: float
    side: str               # which liquidity was taken: BSL or SSL
    implies: Direction      # SSL sweep -> bullish reversal bias (BUY); BSL sweep -> SELL


def liquidity_pools(c: Candles, swings: list[Swing], atr_value: float,
                    tolerance_atr: float = 0.15) -> list[LiquidityPool]:
    """Untaken swing highs/lows, clustered when within `tolerance_atr` * ATR.
    Only swings already confirmed by the last bar are used."""
    n = len(c)
    if n == 0 or not atr_value or atr_value != atr_value:
        return []
    tol = atr_value * tolerance_atr
    pools: list[LiquidityPool] = []
    for is_high, side in ((True, "BSL"), (False, "SSL")):
        pts = [s for s in swings if s.is_high == is_high and s.confirmed_at <= n - 1]
        # drop levels already taken by later price action
        alive = []
        for s in pts:
            after = c.high[s.index + 1:] if is_high else c.low[s.index + 1:]
            taken = (after.max() > s.price) if is_high else (after.min() < s.price)
            if len(after) and taken:
                continue
            alive.append(s)
        alive.sort(key=lambda s: s.price)
        cluster: list[Swing] = []
        for s in alive + [None]:
            if s is not None and cluster and abs(s.price - cluster[-1].price) <= tol:
                cluster.append(s)
                continue
            if cluster:
                price = max(x.price for x in cluster) if is_high else min(x.price for x in cluster)
                pools.append(LiquidityPool(price, side, len(cluster), max(x.index for x in cluster)))
            cluster = [s] if s is not None else []
    return pools


def detect_sweeps(c: Candles, swings: list[Swing], lookback: int = 30) -> list[Sweep]:
    """A sweep = wick through a known swing level with the close back inside.
    Only swings confirmed before the sweeping bar count (no look-ahead)."""
    n = len(c)
    out: list[Sweep] = []
    start = max(0, n - lookback)
    for i in range(start, n):
        known = [s for s in swings if s.confirmed_at < i and s.index >= i - 120]
        for s in known:
            if s.is_high and c.high[i] > s.price and c.close[i] < s.price:
                # level must still have been untaken between swing and this bar
                if c.high[s.index + 1:i].max(initial=-1e18) <= s.price:
                    out.append(Sweep(i, s.price, "BSL", Direction.SELL))
            if (not s.is_high) and c.low[i] < s.price and c.close[i] > s.price:
                if c.low[s.index + 1:i].min(initial=1e18) >= s.price:
                    out.append(Sweep(i, s.price, "SSL", Direction.BUY))
    return out
