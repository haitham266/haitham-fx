"""Frozen per-signal chart. Computed from the same full series and settings as analysis."""
from __future__ import annotations

import math
from ..engine import trend_targets as tt


def snapshot(opp, candles, cfg, *, stale: bool = False):
    if opp.strategy != "trend_targets" or candles is None:
        return None
    result = tt.compute(candles, tt.TrendTargetsConfig(
        trend_length=cfg.trend_length, set_targets=cfg.set_targets))
    signal = next((s for s in result.signals
                   if f"{opp.symbol}:{opp.timeframe.value}:{s.direction.value}:trend_targets:{s.time}" == opp.setup_key), None)
    if signal is None:
        return None
    # Keep context before the signal and every available closed bar after it.
    start = max(0, min(signal.index - 90, len(candles) - 150))
    end = min(len(candles), signal.index + 61)
    def finite(v):
        return float(v) if math.isfinite(v) else None
    bars = []
    for i in range(start, end):
        up = result.trend_path[i]
        bars.append({"t": int(candles.time[i].astype("int64")),
                     "o": float(candles.open[i]), "h": float(candles.high[i]),
                     "l": float(candles.low[i]), "c": float(candles.close[i]),
                     "band": finite(result.lower_path[i] if up else result.upper_path[i]) if up is not None else None,
                     "up": up})
    return {"schema_version": 1, "symbol": opp.symbol, "timeframe": opp.timeframe.value,
            "source": opp.data_source, "captured_at": opp.issued_at.isoformat(),
            "stale": stale, "signal_time": signal.time, "candles": bars,
            "markers": [{"t": s.time, "direction": s.direction.value}
                        for s in result.signals if start <= s.index < end]}
