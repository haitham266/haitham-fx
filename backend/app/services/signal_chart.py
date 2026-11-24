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
    return chart_data(opp, candles, result, signal, stale=stale)


def chart_data(opp, candles, result, signal, *, stale=False, current=False):
    # Keep context before the signal and every available closed bar after it.
    start = max(0, min(signal.index - 90, len(candles) - 150))
    end = len(candles) if current else min(len(candles), signal.index + 61)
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


def current_setup(candles, cfg, now, source, previous=None, *, stale=False):
    """Indicator state, NOT a recommendation. Never applies expiry, score or live filters."""
    from types import SimpleNamespace
    from ..engine.models import Timeframe
    result = tt.compute(candles, tt.TrendTargetsConfig(
        trend_length=cfg.trend_length, set_targets=cfg.set_targets))
    sig = result.last_signal
    if sig is None or (previous is not None and sig.time < previous.get("signal_time", 0)):
        if previous is None:
            return None
        return {**previous, "stale": True}  # No current overlap: retain, but flag the gap.
    same = previous is not None and previous.get("signal_time") == sig.time
    # Freeze original prices for the same setup even as the rolling ATR seed advances.
    entry = previous["entry"] if same else sig.entry
    stop = previous["stop_loss"] if same else sig.stop
    targets = previous["take_profits"] if same else list(sig.targets)
    hits = list(previous.get("targets_touched", [False]*3)) if same else [False]*3
    stop_hit = bool(previous.get("stop_touched")) if same else False
    for i in range(sig.index + 1, len(candles)):
        lo, hi = float(candles.low[i]), float(candles.high[i])
        hits = [bool(hit or lo <= price <= hi) for hit,price in zip(hits,targets)]
        stop_hit = bool(stop_hit or lo <= stop <= hi)
    proxy = SimpleNamespace(symbol="XAUUSD", timeframe=Timeframe.H1,
                            data_source=source, issued_at=now)
    chart = chart_data(proxy,candles,result,sig,stale=stale,current=True)
    chart["available"] = True
    return {"signal_time": sig.time, "direction": sig.direction.value,
            "entry": float(entry), "stop_loss": float(stop), "take_profits": [float(p) for p in targets],
            "targets_touched": hits, "stop_touched": stop_hit,
            "as_of": candles.last_time().isoformat(), "source": source,
            "stale": stale, "chart": chart}
