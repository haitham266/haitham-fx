"""Macro data for gold & USD: Alpha Vantage (primary) and Financial Modeling Prep (secondary).

Alpha Vantage (https://www.alphavantage.co/documentation/), free key: 25 requests/day.
  TREASURY_YIELD (10year, daily), FEDERAL_FUNDS_RATE (monthly), CPI (monthly),
  NEWS_SENTIMENT (topics + tickers, with per-ticker sentiment scores).
FMP (https://site.financialmodelingprep.com/developer/docs), free key: 250 requests/day.
  /stable/treasury-rates (fallback for yields), /stable/news/forex-latest (headlines).
Every parser tolerates missing fields; a provider that is not configured or fails is skipped.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .base import NotConfigured, ProviderError

AV_URL = "https://www.alphavantage.co/query"
FMP_URL = "https://financialmodelingprep.com/stable"


def _check_av(payload) -> dict:
    if not isinstance(payload, dict):
        raise ProviderError("Alpha Vantage: bad payload")
    for k in ("Error Message", "Information", "Note"):
        if k in payload and len(payload) <= 2:
            raise ProviderError(f"Alpha Vantage: {str(payload[k])[:160]}")
    return payload


def parse_av_series(payload) -> list[tuple[str, float]]:
    """TREASURY_YIELD / FEDERAL_FUNDS_RATE / CPI -> [(date, value)] newest first; '.' values skipped."""
    p = _check_av(payload)
    out = []
    for row in p.get("data") or []:
        try:
            out.append((row["date"], float(row["value"])))
        except (KeyError, ValueError, TypeError):
            continue
    if not out:
        raise ProviderError("Alpha Vantage: empty series")
    out.sort(key=lambda r: r[0], reverse=True)
    return out


def parse_av_news(payload, focus_tickers=("FOREX:USD",)) -> list[dict]:
    p = _check_av(payload)
    items = []
    for f in p.get("feed") or []:
        try:
            t = datetime.strptime(f["time_published"][:15], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        ts = {x.get("ticker"): float(x.get("ticker_sentiment_score", 0) or 0)
              for x in f.get("ticker_sentiment") or [] if x.get("ticker") in focus_tickers}
        items.append({
            "time": t.isoformat(), "title": (f.get("title") or "").strip(), "source": f.get("source", ""),
            "url": f.get("url", ""), "sentiment": float(f.get("overall_sentiment_score", 0) or 0),
            "label": f.get("overall_sentiment_label", ""), "ticker_sentiment": ts,
        })
    items.sort(key=lambda x: x["time"], reverse=True)
    return items


def parse_fmp_treasury(payload) -> list[tuple[str, float]]:
    if not isinstance(payload, list):
        raise ProviderError("FMP treasury: bad payload")
    out = []
    for r in payload:
        v = r.get("year10")
        if r.get("date") and v is not None:
            out.append((r["date"], float(v)))
    if not out:
        raise ProviderError("FMP treasury: empty")
    out.sort(key=lambda r: r[0], reverse=True)
    return out


def parse_fmp_news(payload) -> list[dict]:
    if not isinstance(payload, list):
        raise ProviderError("FMP news: bad payload")
    out = []
    for r in payload:
        ts = r.get("publishedDate") or ""
        try:
            t = datetime.fromisoformat(ts.replace(" ", "T")).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        out.append({"time": t.isoformat(), "title": (r.get("title") or "").strip(), "source": r.get("publisher") or r.get("site", ""),
                    "url": r.get("url", ""), "symbol": r.get("symbol", ""), "sentiment": None, "label": ""})
    out.sort(key=lambda x: x["time"], reverse=True)
    return out


class MacroClient:
    def __init__(self, av_key: str | None, fmp_key: str | None, client=None):
        self.av_key, self.fmp_key = av_key, fmp_key
        self._client = client

    async def _http(self):
        if self._client is None:
            import httpx
            self._client = httpx.AsyncClient(timeout=30, headers={"User-Agent": "TraderIntelligence/1.1"})
        return self._client

    async def _get(self, url: str, params: dict):
        c = await self._http()
        try:
            r = await c.get(url, params=params)
        except Exception as e:
            raise ProviderError(f"network error: {e}") from e
        if r.status_code >= 400:
            raise ProviderError(f"HTTP {r.status_code}: {r.text[:120]}")
        return r.json()

    async def av(self, function: str, **params):
        if not self.av_key:
            raise NotConfigured("ALPHAVANTAGE_API_KEY not set")
        return await self._get(AV_URL, {"function": function, "apikey": self.av_key, **params})

    async def fmp(self, path: str, **params):
        if not self.fmp_key:
            raise NotConfigured("FMP_API_KEY not set")
        return await self._get(f"{FMP_URL}/{path}", {"apikey": self.fmp_key, **params})

    async def close(self):
        if self._client is not None:
            await self._client.aclose()
