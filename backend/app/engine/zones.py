"""Supply/demand zones: Order Blocks and Fair Value Gaps (price imbalances)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import Candles, Direction
from .structure import StructureBreak


@dataclass
class Zone:
    kind: str               # "OB" | "FVG"
    direction: Direction    # BUY = demand, SELL = supply
    low: float
    high: float
    index: int              # bar that created the zone
    touched: bool = False   # price has returned into the zone since creation
    tags: list[str] = field(default_factory=list)

    @property
    def mid(self) -> float:
        return (self.low + self.high) / 2

    def contains(self, price: float) -> bool:
        return self.low <= price <= self.high

    def overlaps(self, other: "Zone") -> bool:
        return self.low <= other.high and other.low <= self.high


def fair_value_gaps(c: Candles, min_size: float = 0.0, max_age: int = 150) -> list[Zone]:
    """Three-candle imbalances that have not been completely filled by the last bar."""
    n = len(c)
    out: list[Zone] = []
    for i in range(max(2, n - max_age), n):
        if c.low[i] > c.high[i - 2] and c.low[i] - c.high[i - 2] > min_size:
            z = Zone("FVG", Direction.BUY, float(c.high[i - 2]), float(c.low[i]), i)
            later = c.low[i + 1:]
            if len(later) and later.min() <= z.low:
                continue  # fully filled
            z.touched = bool(len(later) and later.min() <= z.high)
            out.append(z)
        if c.high[i] < c.low[i - 2] and c.low[i - 2] - c.high[i] > min_size:
            z = Zone("FVG", Direction.SELL, float(c.high[i]), float(c.low[i - 2]), i)
            later = c.high[i + 1:]
            if len(later) and later.max() >= z.high:
                continue
            z.touched = bool(len(later) and later.max() >= z.low)
            out.append(z)
    return out


def order_blocks(c: Candles, breaks: list[StructureBreak], search: int = 20) -> list[Zone]:
    """The last opposite-colour candle before the impulse that produced a break of structure.
    Invalidated once a later candle CLOSES beyond the far side of the block."""
    out: list[Zone] = []
    seen: set[int] = set()
    for b in breaks:
        lo = max(0, b.index - search)
        seg = range(b.index, lo - 1, -1)
        ob_i = None
        if b.direction is Direction.BUY:
            # impulse origin = lowest low of the leg; OB = last bearish candle at/before it
            origin = min(range(lo, b.index + 1), key=lambda j: c.low[j])
            for j in seg:
                if j <= origin and c.close[j] < c.open[j]:
                    ob_i = j
                    break
        else:
            origin = max(range(lo, b.index + 1), key=lambda j: c.high[j])
            for j in seg:
                if j <= origin and c.close[j] > c.open[j]:
                    ob_i = j
                    break
        if ob_i is None or ob_i in seen:
            continue
        seen.add(ob_i)
        z = Zone("OB", b.direction, float(c.low[ob_i]), float(c.high[ob_i]), ob_i, tags=[b.kind])
        after_close = c.close[b.index + 1:]
        if b.direction is Direction.BUY:
            if len(after_close) and after_close.min() < z.low:
                continue
            z.touched = bool(len(c.low[b.index + 1:]) and c.low[b.index + 1:].min() <= z.high)
        else:
            if len(after_close) and after_close.max() > z.high:
                continue
            z.touched = bool(len(c.high[b.index + 1:]) and c.high[b.index + 1:].max() >= z.low)
        out.append(z)
    return out


def tag_confluence(obs: list[Zone], fvgs: list[Zone]) -> None:
    for ob in obs:
        if any(f.direction is ob.direction and f.overlaps(ob) for f in fvgs):
            if "FVG" not in ob.tags:
                ob.tags.append("FVG")
