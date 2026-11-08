"""OANDA v20 REST adapter — market data only (https://developer.oanda.com/rest-live-v20/).

* Free demo ("practice") account -> personal API token issued instantly.
* Candles: GET /v3/instruments/{inst}/candles?granularity=H1&count=N&price=BAM
  (bid, ask and mid OHLC; max 5000 per request). Daily candles aligned to 00:00 UTC,
  weekly to Monday, so they match the engine's resampling.
* Real spread is measured from bid/ask candles and exposed via `spread_of()`.
* This adapter NEVER places orders; no trading endpoint is implemented.
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from ..engine.models import Candles, Timeframe
from .base import DataProvider, NotConfigured, ProviderError, Quote, Unsupported, drop_incomplete

HOSTS = {"practice": "https://api-fxpractice.oanda.com", "live": "https://api-fxtrade.oanda.com"}
GRAN = {
    Timeframe.M5: "M5", Timeframe.M15: "M15", Timeframe.M30: "M30", Timeframe.H1: "H1",
    Timeframe.H4: "H4", Timeframe.D1: "D", Timeframe.W1: "W", Timeframe.MN: "M",
}


def parse_candles(payload: dict) -> tuple[Candles, float | None]:
    """Returns (completed mid candles, median spread of the last 50 bars or None)."""
    if not isinstance(payload, dict) or "candles" not in payload:
        raise ProviderError(f"OANDA: {payload.get('errorMessage', 'bad payload') if isinstance(payload, dict) else 'bad payload'}")
    rows, spreads = [], []
    for c in payload["candles"]:
        if not c.get("complete", False):
            continue
        t = float(c["time"]) if isinstance(c["time"], (int, float)) or str(c["time"]).replace(".", "").isdigit() \
            else datetime.fromisoformat(str(c["time"])[:26].rstrip("Z") + "+00:00").timestamp()
        m = c.get("mid")
        b, a = c.get("bid"), c.get("ask")
        if m is None and b and a:
            m = {k: (float(b[k]) + float(a[k])) / 2 for k in "ohlc"}
        if m is None:
            continue
        rows.append((int(t), float(m["o"]), float(m["h"]), float(m["l"]), float(m["c"]), float(c.get("volume", 0))))
        if b and a:
            spreads.append(float(a["c"]) - float(b["c"]))
    if not rows:
        raise ProviderError("OANDA returned no completed candles")
    spread = float(np.median(spreads[-50:])) if spreads else None
    return Candles.from_rows(rows), spread


class OandaProvider(DataProvider):
    name = "oanda"

    def __init__(self, token: str | None, env: str = "practice", account_id: str | None = None, client=None):
        self.token = token
        self.host = HOSTS.get(env, HOSTS["practice"])
        self.account_id = account_id
        self._client = client
        self._spreads: dict[str, float] = {}

    def configured(self) -> bool:
        return bool(self.token)

    def supports(self, tf: Timeframe) -> bool:
        return tf in GRAN

    def spread_of(self, provider_symbol: str) -> float | None:
        return self._spreads.get(provider_symbol)

    async def _http(self):
        if self._client is None:
            import httpx
            self._client = httpx.AsyncClient(timeout=20)
        return self._client

    async def _get(self, path: str, params: dict | None = None) -> dict:
        if not self.configured():
            raise NotConfigured("OANDA_API_TOKEN is not set")
        client = await self._http()
        try:
            r = await client.get(f"{self.host}{path}", params=params, headers={
                "Authorization": f"Bearer {self.token}", "Accept-Datetime-Format": "UNIX"})
        except Exception as e:
            raise ProviderError(f"OANDA network error: {e}") from e
        if r.status_code == 401:
            raise ProviderError("OANDA rejected the token (401) — check OANDA_API_TOKEN / OANDA_ENV")
        if r.status_code == 400 and "instrument" in r.text.lower():
            raise Unsupported(f"OANDA instrument not available: {path}")
        if r.status_code >= 400:
            raise ProviderError(f"OANDA HTTP {r.status_code}: {r.text[:200]}")
        return r.json()

    async def candles(self, provider_symbol: str, tf: Timeframe, count: int) -> Candles:
        if tf not in GRAN:
            raise Unsupported(tf.value)
        data = await self._get(f"/v3/instruments/{provider_symbol}/candles", {
            "granularity": GRAN[tf], "count": min(max(count + 1, 2), 5000), "price": "BAM",
            "dailyAlignment": 0, "alignmentTimezone": "UTC", "weeklyAlignment": "Monday"})
        c, spread = parse_candles(data)
        if spread is not None:
            self._spreads[provider_symbol] = spread
        return drop_incomplete(c, tf)

    async def _account(self) -> str:
        if not self.account_id:
            data = await self._get("/v3/accounts")
            accts = data.get("accounts") or []
            if not accts:
                raise ProviderError("OANDA token has no accounts")
            self.account_id = accts[0]["id"]
        return self.account_id

    async def quote(self, provider_symbol: str) -> Quote:
        acct = await self._account()
        data = await self._get(f"/v3/accounts/{acct}/pricing", {"instruments": provider_symbol})
        p = (data.get("prices") or [None])[0]
        if not p:
            raise ProviderError("no price")
        bid, ask = float(p["bids"][0]["price"]), float(p["asks"][0]["price"])
        self._spreads[provider_symbol] = ask - bid
        return Quote(provider_symbol, bid, ask, (bid + ask) / 2,
                     datetime.fromtimestamp(float(p["time"]), tz=timezone.utc), self.name)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
