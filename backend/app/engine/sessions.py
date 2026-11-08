"""Trading sessions, kill zones and the Asian range — key timing context for gold.

Times are UTC and fixed (no DST shifting) so they are deterministic and testable:
  Asia     00:00–07:00   (range builder; its high/low are classic liquidity)
  London   07:00–16:00   kill zone 07:00–10:00
  New York 12:00–21:00   kill zone 12:00–15:00  (overlap 12:00–16:00 = highest gold volume)
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

import numpy as np

from .models import Candles, Direction

ASIA = (time(0), time(7))
LONDON = (time(7), time(16))
NEW_YORK = (time(12), time(21))
LONDON_KZ = (time(7), time(10))
NY_KZ = (time(12), time(15))


def _in(t: time, rng: tuple[time, time]) -> bool:
    return rng[0] <= t < rng[1]


def session_name(now: datetime) -> str:
    t = now.astimezone(timezone.utc).time()
    if _in(t, LONDON) and _in(t, NEW_YORK):
        return "LONDON_NY_OVERLAP"
    if _in(t, NEW_YORK):
        return "NEW_YORK"
    if _in(t, LONDON):
        return "LONDON"
    if _in(t, ASIA):
        return "ASIA"
    return "OFF_HOURS"


def kill_zone(now: datetime) -> str | None:
    t = now.astimezone(timezone.utc).time()
    if _in(t, LONDON_KZ):
        return "LONDON_KZ"
    if _in(t, NY_KZ):
        return "NY_KZ"
    return None


@dataclass
class AsianRange:
    day: str
    high: float
    low: float
    swept_high: bool       # price traded above the range high after 07:00
    swept_low: bool
    reclaimed_after_sweep: bool  # close back inside the range after a sweep

    def implies(self) -> Direction | None:
        """Classic gold pattern: sweep one side of Asia, then reverse."""
        if self.swept_low and not self.swept_high and self.reclaimed_after_sweep:
            return Direction.BUY
        if self.swept_high and not self.swept_low and self.reclaimed_after_sweep:
            return Direction.SELL
        return None

    def to_dict(self) -> dict:
        d = self.implies()
        return {"day": self.day, "high": self.high, "low": self.low, "swept_high": self.swept_high,
                "swept_low": self.swept_low, "reclaimed": self.reclaimed_after_sweep,
                "implies": d.value if d else None}


def asian_range(c: Candles, now: datetime) -> AsianRange | None:
    """Uses intraday candles (≤ H1) of the current UTC day. Needs the Asia window to be complete."""
    if not len(c):
        return None
    now = now.astimezone(timezone.utc)
    day = now.date()
    start = np.datetime64(datetime.combine(day, ASIA[0]).replace(tzinfo=None), "s")
    end = np.datetime64(datetime.combine(day, ASIA[1]).replace(tzinfo=None), "s")
    t = c.time.astype("datetime64[s]")
    asia = (t >= start) & (t < end)
    if asia.sum() < 3 or now.time() < ASIA[1]:
        return None
    hi, lo = float(c.high[asia].max()), float(c.low[asia].min())
    after = t >= end
    swept_high = bool(after.any() and c.high[after].max() > hi)
    swept_low = bool(after.any() and c.low[after].min() < lo)
    reclaimed = bool(after.any() and lo <= c.close[after][-1] <= hi) if (swept_high or swept_low) else False
    return AsianRange(day.isoformat(), hi, lo, swept_high, swept_low, reclaimed)


def round_number_step(price: float) -> float:
    """Psychological level spacing by price scale (gold ~4000 -> 50, FX ~1.1 -> 0.005)."""
    a = abs(price)
    if a >= 10000:
        return 500.0
    if a >= 1000:
        return 50.0
    if a >= 100:
        return 1.0 if a < 200 else 5.0
    if a >= 10:
        return 0.5
    return 0.005


def round_levels(price: float, n: int = 2) -> list[float]:
    step = round_number_step(price)
    base = np.floor(price / step) * step
    return [round(float(base + k * step), 6) for k in range(-n + 1, n + 1)]


def near_round(price: float, atr: float, step: float | None = None) -> float | None:
    """Closest round level within 0.3 ATR of `price`, else None."""
    step = step or round_number_step(price)
    lvl = round(price / step) * step
    return float(lvl) if atr and abs(price - lvl) <= 0.3 * atr else None


def next_session_change(now: datetime) -> datetime:
    now = now.astimezone(timezone.utc)
    marks = [time(0), time(7), time(12), time(16), time(21)]
    for m in marks:
        cand = datetime.combine(now.date(), m, tzinfo=timezone.utc)
        if cand > now:
            return cand
    return datetime.combine(now.date() + timedelta(days=1), marks[0], tzinfo=timezone.utc)
