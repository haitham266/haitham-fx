"""Candle fetching with caching, provider fail-over, staleness checks and health logging."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

from ..db import repo
from ..db.database import Database
from ..engine.freshness import is_stale
from ..engine.models import Candles, Timeframe
from ..providers.base import DataProvider, NotConfigured, ProviderError, Unsupported
from ..providers.registry import candidates_for
from ..providers.symbols import CONVERSION_PAIRS

log = logging.getLogger(__name__)

BARS = {Timeframe.MN: 120, Timeframe.W1: 260}
# 1000 bars: the trend-band engine's ATR is recursive (Wilder), so band values depend on
# seed depth. scripts/fidelity_check.py shows recent signals match full-history behavior
# 100% from a 1000-bar window; 500 bars was not enough in choppy regimes.
DEFAULT_BARS = 1000


class DataUnavailable(Exception):
    pass


@dataclass
class Series:
    candles: Candles
    source: str
    fetched_at: datetime
    stale: bool


class MarketDataService:
    def __init__(self, db: Database, providers: list[DataProvider],
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self.db = db
        self.providers = providers
        self.clock = clock
        self._cache: dict[tuple[str, Timeframe], Series] = {}
        self.spreads: dict[str, float] = {}     # measured spread per canonical symbol

    def _needs_refresh(self, s: Series | None, tf: Timeframe, now: datetime) -> bool:
        if s is None:
            return True
        last = s.candles.last_time()
        if last is None:
            return True
        # a new candle can only exist once last_open + 2*duration has passed
        next_close = last + tf.duration * 2 if tf is not Timeframe.MN else last + timedelta(days=62)
        min_gap = min(tf.duration, timedelta(hours=6))
        return now >= next_close and now - s.fetched_at >= min_gap / 3

    async def series(self, asset: dict, tf: Timeframe, force: bool = False) -> Series:
        key = (asset["symbol"], tf)
        now = self.clock()
        cached = self._cache.get(key)
        if not force and not self._needs_refresh(cached, tf, now):
            cached.stale = is_stale(cached.candles.last_time(), tf, now, asset["asset_class"])
            return cached
        errors = []
        for provider, sym in candidates_for(asset, self.providers):
            if not provider.supports(tf):
                continue
            try:
                c = await provider.candles(sym, tf, BARS.get(tf, DEFAULT_BARS))
                repo.record_provider(self.db, provider.name, True)
                spread_of = getattr(provider, "spread_of", None)
                if spread_of and spread_of(sym) is not None:
                    self.spreads[asset["symbol"]] = spread_of(sym)
                s = Series(c, provider.name, now, is_stale(c.last_time(), tf, now, asset["asset_class"]))
                self._cache[key] = s
                return s
            except (NotConfigured, Unsupported) as e:
                errors.append(f"{provider.name}: {e}")
            except ProviderError as e:
                repo.record_provider(self.db, provider.name, False, str(e))
                errors.append(f"{provider.name}: {e}")
                log.warning("provider %s failed for %s %s: %s", provider.name, asset["symbol"], tf.value, e)
        if cached is not None:
            # serve last good data but flag it — never silently
            cached.stale = True
            return cached
        if not candidates_for(asset, self.providers):
            raise DataUnavailable(f"لا يوجد مزود بيانات مُعدّ لـ {asset['symbol']}")
        raise DataUnavailable("; ".join(errors) or "no provider supports this timeframe")

    async def iron_stops_snapshot(self, now):
        """Execution-side inputs cannot be reconstructed from composite closed candles.

        Deliberately no mid +/- typical_spread, no UTC-as-broker-date assumption,
        no mixed-vendor prices and no unvalidated Python indicator substitution.
        A future broker/MT5 bridge must implement this entire typed contract.
        """
        raise DataUnavailable("No validated Iron Stops execution-context adapter: "
                              "real bid/ask, forming M30 open, broker clock, MT5 buffers required")

    async def multi(self, asset: dict, tfs: list[Timeframe]) -> tuple[dict[Timeframe, Candles], dict]:
        """Returns candles per TF plus metadata {source, stale_tfs, errors}."""
        out: dict[Timeframe, Candles] = {}
        meta = {"sources": set(), "stale": [], "errors": []}
        for tf in tfs:
            try:
                s = await self.series(asset, tf)
                out[tf] = s.candles
                meta["sources"].add(s.source)
                if s.stale:
                    meta["stale"].append(tf.value)
            except DataUnavailable as e:
                meta["errors"].append(f"{tf.value}: {e}")
        meta["sources"] = sorted(meta["sources"])
        return out, meta

    def cached_close(self, symbol: str) -> float | None:
        best = None
        for (sym, tf), s in self._cache.items():
            if sym == symbol and len(s.candles):
                if best is None or tf.minutes < best[0]:
                    best = (tf.minutes, float(s.candles.close[-1]))
        return best[1] if best else None

    async def mid_prices(self, needed_quotes: set[str]) -> dict[str, float]:
        """FX prices for converting P&L to the account currency. Uses cached closes when
        available and fetches H1 data for missing conversion pairs."""
        out: dict[str, float] = {}
        for pair in CONVERSION_PAIRS:
            base, quote = pair[:3], pair[3:]
            if not ({base, quote} & needed_quotes):
                continue
            px = self.cached_close(pair)
            if px is None:
                asset = repo.get_asset(self.db, pair) or {
                    "symbol": pair, "asset_class": "fx",
                    "provider_symbols": {"twelvedata": f"{base}/{quote}", "forexcom": f"{base}/{quote}"}}
                try:
                    px = float((await self.series(asset, Timeframe.H1)).candles.close[-1])
                except DataUnavailable:
                    continue
            out[pair] = px
        return out
