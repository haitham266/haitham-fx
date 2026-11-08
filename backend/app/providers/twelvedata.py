"""Twelve Data REST adapter (https://twelvedata.com/docs).

Free "Basic" plan: 8 credits/minute, 800/day, forex + crypto (incl. XAU/USD, XAG/USD).
Index CFDs (NAS100/US500) are not on the free plan -> those assets map to None.
"""
from __future__ import annotations

from datetime import datetime, timezone

from ..engine.models import Candles, Timeframe
from .base import (DataProvider, NotConfigured, ProviderError, Quote, RateLimiter,
                   Unsupported, drop_incomplete)

BASE_URL = "https://api.twelvedata.com"
INTERVALS = {
    Timeframe.M5: "5min", Timeframe.M15: "15min", Timeframe.M30: "30min", Timeframe.H1: "1h",
    Timeframe.H4: "4h", Timeframe.D1: "1day", Timeframe.W1: "1week", Timeframe.MN: "1month",
}


def parse_time_series(payload: dict) -> Candles:
    """Parse /time_series JSON (values newest-first, timezone=UTC)."""
    if not isinstance(payload, dict):
        raise ProviderError("unexpected payload")
    if payload.get("status") == "error":
        code = payload.get("code")
        msg = payload.get("message", "error")
        if code in (400, 404) and "symbol" in msg.lower():
            raise Unsupported(msg)
        raise ProviderError(f"twelvedata {code}: {msg}")
    values = payload.get("values")
    if not values:
        raise ProviderError("twelvedata returned no candles")
    rows = []
    for v in reversed(values):
        ts = v["datetime"]
        fmt = "%Y-%m-%d %H:%M:%S" if " " in ts else "%Y-%m-%d"
        t = datetime.strptime(ts, fmt).replace(tzinfo=timezone.utc)
        rows.append((t, float(v["open"]), float(v["high"]), float(v["low"]), float(v["close"]),
                     float(v["volume"]) if v.get("volume") not in (None, "") else 0.0))
    return Candles.from_rows(rows)


class TwelveDataProvider(DataProvider):
    name = "twelvedata"

    def __init__(self, api_key: str | None, credits_per_minute: int = 8, client=None,
                 daily_budget: int = 780):
        self.api_key = api_key
        self.limiter = RateLimiter(credits_per_minute)
        self._client = client
        self.daily_budget = daily_budget          # free plan = 800/day; keep a safety margin
        self._day = None
        self._used_today = 0

    def configured(self) -> bool:
        return bool(self.api_key)

    def supports(self, tf: Timeframe) -> bool:
        return tf in INTERVALS

    async def _http(self):
        if self._client is None:
            import httpx
            self._client = httpx.AsyncClient(timeout=20)
        return self._client

    async def _get(self, path: str, params: dict) -> dict:
        if not self.configured():
            raise NotConfigured("TWELVEDATA_API_KEY is not set")
        today = datetime.now(timezone.utc).date()
        if self._day != today:
            self._day, self._used_today = today, 0
        if self._used_today >= self.daily_budget:
            raise ProviderError(f"twelvedata daily budget reached ({self.daily_budget} calls)")
        await self.limiter.acquire()
        self._used_today += 1
        client = await self._http()
        try:
            r = await client.get(f"{BASE_URL}{path}", params={**params, "apikey": self.api_key})
        except Exception as e:  # network
            raise ProviderError(f"twelvedata network error: {e}") from e
        if r.status_code == 429:
            raise ProviderError("twelvedata rate limit reached")
        if r.status_code >= 400:
            raise ProviderError(f"twelvedata HTTP {r.status_code}")
        return r.json()

    async def candles(self, provider_symbol: str, tf: Timeframe, count: int) -> Candles:
        if tf not in INTERVALS:
            raise Unsupported(f"timeframe {tf.value}")
        payload = await self._get("/time_series", {
            "symbol": provider_symbol, "interval": INTERVALS[tf],
            "outputsize": min(max(count + 1, 2), 5000), "timezone": "UTC", "order": "desc"})
        return drop_incomplete(parse_time_series(payload), tf)

    async def quote(self, provider_symbol: str) -> Quote:
        payload = await self._get("/price", {"symbol": provider_symbol})
        if "price" not in payload:
            raise ProviderError(payload.get("message", "no price"))
        return Quote(provider_symbol, None, None, float(payload["price"]),
                     datetime.now(timezone.utc), self.name)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
