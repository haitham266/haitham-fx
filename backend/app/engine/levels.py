"""Key price levels: support/resistance clusters, Fibonacci, previous day/week ranges."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .models import Candles, Timeframe
from .structure import StructureResult, Swing

FIB_RATIOS = (0.236, 0.382, 0.5, 0.618, 0.705, 0.786)


@dataclass(frozen=True)
class Level:
    price: float
    kind: str        # SUPPORT | RESISTANCE | PDH | PDL | PWH | PWL | DO | WO | FIB_x
    strength: int = 1


def sr_levels(c: Candles, swings: list[Swing], atr_value: float, max_levels: int = 6) -> list[Level]:
    if not len(c) or not swings or not atr_value or atr_value != atr_value:
        return []
    tol = atr_value * 0.35
    prices = sorted(s.price for s in swings)
    clusters: list[list[float]] = []
    for p in prices:
        if clusters and p - clusters[-1][-1] <= tol:
            clusters[-1].append(p)
        else:
            clusters.append([p])
    last = float(c.close[-1])
    out = []
    for cl in clusters:
        price = float(np.mean(cl))
        out.append(Level(price, "SUPPORT" if price < last else "RESISTANCE", len(cl)))
    out.sort(key=lambda lv: (-lv.strength, abs(lv.price - last)))
    return sorted(out[:max_levels], key=lambda lv: lv.price)


def fibonacci(structure: StructureResult, bullish: bool) -> list[Level]:
    """Retracement levels of the last impulse leg."""
    hi, lo = structure.last_high, structure.last_low
    if not hi or not lo or hi.price <= lo.price:
        return []
    rng = hi.price - lo.price
    out = []
    for r in FIB_RATIOS:
        p = hi.price - rng * r if bullish else lo.price + rng * r
        out.append(Level(round(p, 10), f"FIB_{r}"))
    return out


def previous_range_levels(daily: Candles | None, weekly: Candles | None) -> list[Level]:
    """Uses the last *completed* D1/W1 bars that callers pass in."""
    out: list[Level] = []
    if daily is not None and len(daily) >= 1:
        out += [Level(float(daily.high[-1]), "PDH", 2), Level(float(daily.low[-1]), "PDL", 2),
                Level(float(daily.close[-1]), "PDC", 1)]
    if weekly is not None and len(weekly) >= 1:
        out += [Level(float(weekly.high[-1]), "PWH", 3), Level(float(weekly.low[-1]), "PWL", 3)]
    return out


def resample(c: Candles, tf: Timeframe, include_partial: bool = False) -> Candles:
    """Aggregate lower-timeframe candles into `tf`. The last bucket is dropped unless it is
    complete (or include_partial=True) — critical to avoid look-ahead in backtests.
    D1 buckets are UTC days; W1 starts Monday 00:00 UTC; MN = calendar month."""
    if not len(c):
        return c
    t = c.time.astype("datetime64[s]")
    if tf is Timeframe.MN:
        keys = t.astype("datetime64[M]").astype("datetime64[s]")
    elif tf is Timeframe.W1:
        days = t.astype("datetime64[D]")
        # 1970-01-01 was a Thursday; shift so weeks start on Monday
        keys = ((days - np.timedelta64(4, "D")).astype("datetime64[W]")
                + np.timedelta64(4, "D")).astype("datetime64[s]")
    else:
        sec = tf.minutes * 60
        keys = (t.astype("int64") // sec * sec).astype("datetime64[s]")
    rows = []
    start = 0
    n = len(c)
    for i in range(1, n + 1):
        if i == n or keys[i] != keys[start]:
            rows.append((int(keys[start].astype("int64")), float(c.open[start]),
                         float(c.high[start:i].max()), float(c.low[start:i].min()),
                         float(c.close[i - 1]), float(c.volume[start:i].sum())))
            start = i
    if rows and not include_partial:
        # a bucket is complete only if the source data has moved past its end
        last_key = rows[-1][0]
        if tf is Timeframe.MN:
            end = (np.datetime64(last_key, "s").astype("datetime64[M]") + 1).astype("datetime64[s]")
        elif tf is Timeframe.W1:
            end = np.datetime64(last_key, "s") + np.timedelta64(7, "D")
        else:
            end = np.datetime64(last_key, "s") + np.timedelta64(tf.minutes, "m")
        src_step = (c.time[-1] - c.time[-2]) if n > 1 else np.timedelta64(0, "s")
        if c.time[-1] + src_step < end:
            rows.pop()
    return Candles.from_rows(rows)
