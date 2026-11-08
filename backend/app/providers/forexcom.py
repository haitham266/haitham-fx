"""FOREX.com (GAIN Capital / City Index "CIAPI") REST adapter — market data only.

Access requirements (verified from GAIN Capital SDK sources and docs links):
  * A FOREX.com account username + password AND an AppKey, which FOREX.com support issues on
    request (support.en@forex.com). Not every account/region gets API access.
  * Session:  POST {auth_url}/Session  {"UserName","Password","AppKey"} -> {"session", "statusCode":0}
  * Headers on later calls: UserName, Session
  * Market lookup: GET {base}/cfd/markets?MarketName=...  -> {"Markets":[{"MarketId","Name"}]}
  * Bars:  GET {base}/market/{id}/barhistory?interval=MINUTE|HOUR|DAY|WEEK|MONTH&span=N&PriceBars=N
           (max ~4000 bars per request). Minute spans: 1,2,3,5,10,15,30; hour spans: 1,2,4,8.
Live bid/ask streaming uses Lightstreamer and is out of scope for v1; spread falls back to the
asset's configured typical spread.

This adapter NEVER places orders. Trading endpoints are intentionally not implemented.
Status: implemented against the documented contract; must be validated with a real AppKey.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from ..engine.models import Candles, Timeframe
from .base import DataProvider, NotConfigured, ProviderError, Quote, Unsupported, drop_incomplete

TF_MAP = {
    Timeframe.M5: ("MINUTE", 5), Timeframe.M15: ("MINUTE", 15), Timeframe.M30: ("MINUTE", 30),
    Timeframe.H1: ("HOUR", 1), Timeframe.H4: ("HOUR", 4), Timeframe.D1: ("DAY", 1),
    Timeframe.W1: ("WEEK", 1), Timeframe.MN: ("MONTH", 1),
}
_MS_DATE = re.compile(r"/Date\((-?\d+)([+-]\d{4})?\)/")


def parse_bar_date(v) -> datetime:
    """CIAPI dates come as '/Date(1700000000000)/' (ms since epoch, UTC)."""
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000 if v > 1e11 else v, tz=timezone.utc)
    m = _MS_DATE.match(str(v))
    if m:
        return datetime.fromtimestamp(int(m.group(1)) / 1000, tz=timezone.utc)
    return datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(timezone.utc)


def parse_bars(payload: dict) -> Candles:
    bars = (payload or {}).get("PriceBars")
    if not bars:
        raise ProviderError("FOREX.com returned no price bars")
    rows = [(parse_bar_date(b["BarDate"]), float(b["Open"]), float(b["High"]), float(b["Low"]),
             float(b["Close"]), 0.0) for b in bars]
    rows.sort(key=lambda r: r[0])
    dedup = []
    for r in rows:
        if dedup and dedup[-1][0] == r[0]:
            dedup[-1] = r
        else:
            dedup.append(r)
    return Candles.from_rows(dedup)


class ForexComProvider(DataProvider):
    name = "forexcom"

    def __init__(self, username, password, app_key, base_url, auth_url, client=None):
        self.username, self.password, self.app_key = username, password, app_key
        self.base_url, self.auth_url = base_url.rstrip("/"), auth_url.rstrip("/")
        self._client = client
        self._session: str | None = None
        self._market_ids: dict[str, str] = {}

    def configured(self) -> bool:
        return bool(self.username and self.password and self.app_key)

    def supports(self, tf: Timeframe) -> bool:
        return tf in TF_MAP

    async def _http(self):
        if self._client is None:
            import httpx
            self._client = httpx.AsyncClient(timeout=20)
        return self._client

    async def _login(self) -> None:
        if not self.configured():
            raise NotConfigured("FOREXCOM_USERNAME / FOREXCOM_PASSWORD / FOREXCOM_APP_KEY not set")
        client = await self._http()
        try:
            r = await client.post(f"{self.auth_url}/Session", json={
                "UserName": self.username, "Password": self.password, "AppKey": self.app_key})
        except Exception as e:
            raise ProviderError(f"FOREX.com network error: {e}") from e
        data = r.json() if r.content else {}
        if r.status_code >= 400 or data.get("statusCode", 0) != 0 or not data.get("session"):
            # never log the password; surface the broker's status only
            raise ProviderError(f"FOREX.com login failed (HTTP {r.status_code}, status {data.get('statusCode')})")
        self._session = str(data["session"]).strip('"')

    async def _get(self, path: str, retry: bool = True) -> dict:
        if self._session is None:
            await self._login()
        client = await self._http()
        try:
            r = await client.get(f"{self.base_url}{path}",
                                 headers={"UserName": self.username, "Session": self._session})
        except Exception as e:
            raise ProviderError(f"FOREX.com network error: {e}") from e
        if r.status_code in (401, 403) and retry:
            self._session = None
            return await self._get(path, retry=False)
        if r.status_code >= 400:
            raise ProviderError(f"FOREX.com HTTP {r.status_code}")
        return r.json()

    async def market_id(self, name: str) -> str:
        if name in self._market_ids:
            return self._market_ids[name]
        from urllib.parse import quote
        data = await self._get(f"/cfd/markets?MarketName={quote(name)}&MaxResults=10")
        markets = data.get("Markets") or []
        exact = [m for m in markets if str(m.get("Name", "")).lower() == name.lower()]
        pick = (exact or markets)[:1]
        if not pick:
            raise Unsupported(f"FOREX.com market not found: {name}")
        self._market_ids[name] = str(pick[0]["MarketId"])
        return self._market_ids[name]

    async def candles(self, provider_symbol: str, tf: Timeframe, count: int) -> Candles:
        if tf not in TF_MAP:
            raise Unsupported(tf.value)
        mid = await self.market_id(provider_symbol)
        interval, span = TF_MAP[tf]
        n = min(max(count, 2), 4000)
        data = await self._get(f"/market/{mid}/barhistory?interval={interval}&span={span}&PriceBars={n}")
        return drop_incomplete(parse_bars(data), tf)

    async def quote(self, provider_symbol: str) -> Quote:
        mid = await self.market_id(provider_symbol)
        data = await self._get(f"/market/{mid}/barhistory?interval=MINUTE&span=1&PriceBars=1")
        bar = data.get("PartialPriceBar") or (data.get("PriceBars") or [None])[-1]
        if not bar:
            raise ProviderError("no price")
        return Quote(provider_symbol, None, None, float(bar["Close"]), parse_bar_date(bar["BarDate"]), self.name)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
