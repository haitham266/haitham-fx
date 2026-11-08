"""Stale-data detection that understands the FX/CFD weekend close."""
from __future__ import annotations

from datetime import datetime, timedelta

from .models import Timeframe


def market_closed(now: datetime, asset_class: str) -> bool:
    """Approximate retail FX/CFD weekly close: Fri 21:00 UTC -> Sun 21:00 UTC.
    (Exact times move ~1h with US daylight saving; we use the wider window.)"""
    if asset_class == "crypto":
        return False
    wd, h = now.weekday(), now.hour
    if wd == 5:
        return True
    if wd == 4 and h >= 21:
        return True
    if wd == 6 and h < 22:
        return True
    return False


def is_stale(last_candle_open: datetime | None, tf: Timeframe, now: datetime,
             asset_class: str = "fx", tolerance_bars: float = 2.0) -> bool:
    """True when the newest completed candle is older than expected.
    During the weekend close, data up to Friday's close is considered fresh."""
    if last_candle_open is None:
        return True
    if market_closed(now, asset_class):
        return now - last_candle_open > timedelta(days=3) + tf.duration * tolerance_bars
    expected_gap = tf.duration * (1 + tolerance_bars)
    gap = now - last_candle_open
    if tf.minutes >= 1440:
        expected_gap = timedelta(days=4) + tf.duration if tf is not Timeframe.MN else timedelta(days=40)
    # a candle that closed just before the weekend may look old right after Sunday's open
    if now.weekday() == 0 and now.hour < 2 and asset_class != "crypto":
        expected_gap += timedelta(days=2)
    return gap > expected_gap
