"""Builds the cross-asset context for a scan: synthetic DXY + macro view."""
from __future__ import annotations

import logging

from ..engine import dxy
from ..engine.detector import MarketContext
from ..engine.models import Timeframe
from .market_data import DataUnavailable, MarketDataService

log = logging.getLogger(__name__)


def _pair_asset(pair: str) -> dict:
    b, q = pair[:3], pair[3:]
    return {"symbol": pair, "asset_class": "fx",
            "provider_symbols": {"oanda": f"{b}_{q}", "twelvedata": f"{b}/{q}", "forexcom": f"{b}/{q}"}}


async def dollar_state(md: MarketDataService):
    series = {}
    for p in dxy.PAIRS:
        try:
            series[p] = (await md.series(_pair_asset(p), Timeframe.H1)).candles
        except DataUnavailable as e:
            log.info("DXY pair %s unavailable: %s", p, e)
            return None
    out = dxy.compute(series)
    return dxy.state(out[1]) if out else None


async def build(md: MarketDataService, macro_view: dict | None) -> MarketContext:
    return MarketContext(dollar=await dollar_state(md), macro=macro_view)
