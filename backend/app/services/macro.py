"""Macro snapshot (US 10Y yield, Fed funds, CPI, USD news sentiment, headlines) and the
per-asset macro bias that feeds the 'fundamentals' part of the score and the AI analyst.

Call budget (Alpha Vantage free = 25/day): yields every 6h (4), Fed funds and CPI daily (2),
news sentiment every 2h (12)  ->  18 calls/day. FMP is used for yields fallback and forex headlines.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

from ..db.database import Database, iso, parse_iso
from ..providers.base import NotConfigured, ProviderError
from ..providers.macro import (MacroClient, parse_av_news, parse_av_series, parse_fmp_news,
                               parse_fmp_treasury)

log = logging.getLogger(__name__)

TTL = {"us10y": timedelta(hours=6), "fed": timedelta(hours=24), "cpi": timedelta(hours=24),
       "av_news": timedelta(hours=2), "fmp_news": timedelta(hours=1)}
RETRY_AFTER_ERROR = timedelta(minutes=10)
AV_SPACING_S = 1.5          # Alpha Vantage free tier rejects bursts (max ~1 request/second)
# FMP's forex news endpoint returns HTTP 402 on the free plan; it is only called when enabled.
FMP_NEWS_ENABLED = False

METALS = ("XAUUSD", "XAGUSD")
INDICES = ("NAS100", "US500", "US30")


def _ensure_table(db: Database) -> None:
    db.run("""CREATE TABLE IF NOT EXISTS macro_cache (key TEXT PRIMARY KEY, payload TEXT, fetched_at TEXT,
              ok INTEGER NOT NULL DEFAULT 1, error TEXT)""")


def _get(db: Database, key: str) -> dict | None:
    r = db.one("SELECT * FROM macro_cache WHERE key=?", (key,))
    return dict(r) if r else None


def _put(db: Database, key: str, payload=None, error: str | None = None, at: datetime | None = None) -> None:
    now = iso(at or datetime.now(timezone.utc))
    if error is None:
        db.run("""INSERT INTO macro_cache(key, payload, fetched_at, ok, error) VALUES (?,?,?,1,NULL)
                  ON CONFLICT(key) DO UPDATE SET payload=excluded.payload, fetched_at=excluded.fetched_at,
                  ok=1, error=NULL""", (key, json.dumps(payload, ensure_ascii=False), now))
    else:
        # keep the last good payload, only record the error and the attempt time
        db.run("""INSERT INTO macro_cache(key, payload, fetched_at, ok, error) VALUES (?,NULL,?,0,?)
                  ON CONFLICT(key) DO UPDATE SET fetched_at=excluded.fetched_at, ok=0, error=excluded.error""",
               (key, now, error[:300]))


class MacroService:
    def __init__(self, db: Database, client: MacroClient, spacing: float = AV_SPACING_S):
        self.db = db
        self.client = client
        self.spacing = spacing
        _ensure_table(db)

    def _due(self, key: str, now: datetime) -> bool:
        row = _get(self.db, key)
        if row is None or row["fetched_at"] is None:
            return True
        wait = TTL[key] if row["ok"] else min(TTL[key], RETRY_AFTER_ERROR)
        return now - parse_iso(row["fetched_at"]) >= wait

    async def refresh(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        jobs = {
            "us10y": self._yields, "fed": lambda: self._series("FEDERAL_FUNDS_RATE", interval="monthly"),
            "cpi": lambda: self._series("CPI", interval="monthly"), "av_news": self._av_news,
            "fmp_news": self._fmp_news,
        }
        if not FMP_NEWS_ENABLED:
            jobs.pop("fmp_news")
        done = {}
        av_used = False
        for key, fn in jobs.items():
            if not self._due(key, now):
                continue
            if key != "fmp_news":
                if av_used:
                    await asyncio.sleep(self.spacing)
                av_used = True
            try:
                _put(self.db, key, await fn(), at=now)
                done[key] = "ok"
            except NotConfigured as e:
                done[key] = f"skipped: {e}"
            except (ProviderError, Exception) as e:  # never break the scan for macro data
                _put(self.db, key, error=str(e), at=now)
                done[key] = f"error: {e}"
                log.warning("macro %s failed: %s", key, e)
        return done

    async def _series(self, function: str, **params) -> list:
        return parse_av_series(await self.client.av(function, **params))[:400]

    async def _yields(self) -> list:
        try:
            return await self._series("TREASURY_YIELD", interval="daily", maturity="10year")
        except (ProviderError, NotConfigured):
            return parse_fmp_treasury(await self.client.fmp("treasury-rates"))[:400]

    async def _av_news(self) -> list:
        return parse_av_news(await self.client.av("NEWS_SENTIMENT", topics="economy_monetary,economy_macro",
                                                  sort="LATEST", limit="50"))[:50]

    async def _fmp_news(self) -> list:
        return parse_fmp_news(await self.client.fmp("news/forex-latest", page=0, limit=30))[:30]

    # ------------------------------------------------------------------ view
    def snapshot(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        rows = {k: _get(self.db, k) for k in TTL if FMP_NEWS_ENABLED or k != "fmp_news"}
        data = {k: (json.loads(r["payload"]) if r and r["payload"] else None) for k, r in rows.items()}
        return build_view(data, now, updated={k: r["fetched_at"] for k, r in rows.items() if r},
                          errors={k: r["error"] for k, r in rows.items() if r and r["error"]})


def build_view(data: dict, now: datetime, updated: dict | None = None, errors: dict | None = None) -> dict:
    view: dict = {"updated": updated or {}, "errors": errors or {}, "bias": {}, "notes": {}}
    ys = data.get("us10y")
    if ys:
        latest = ys[0]
        past = ys[min(20, len(ys) - 1)]
        chg = round(latest[1] - past[1], 3)
        view["us10y"] = {"value": latest[1], "date": latest[0], "change_20d": chg,
                         "trend": "UP" if chg > 0.15 else "DOWN" if chg < -0.15 else "FLAT"}
    if data.get("fed"):
        view["fed_funds"] = {"value": data["fed"][0][1], "date": data["fed"][0][0]}
    cpi = data.get("cpi")
    if cpi and len(cpi) > 12:
        view["cpi_yoy"] = {"value": round((cpi[0][1] / cpi[12][1] - 1) * 100, 2), "date": cpi[0][0]}

    news = (data.get("av_news") or []) + (data.get("fmp_news") or [])
    news.sort(key=lambda x: x["time"], reverse=True)
    seen, headlines = set(), []
    for n in news:
        key = n["title"].lower()[:80]
        if key and key not in seen:
            seen.add(key)
            headlines.append(n)
    view["headlines"] = headlines[:20]
    cutoff = (now - timedelta(hours=48)).isoformat()
    usd = [n["ticker_sentiment"]["FOREX:USD"] for n in (data.get("av_news") or [])
           if n.get("ticker_sentiment", {}).get("FOREX:USD") is not None and n["time"] >= cutoff]
    if usd:
        avg = sum(usd) / len(usd)
        view["usd_sentiment"] = {"value": round(avg, 3), "articles": len(usd),
                                 "label": "BULLISH" if avg > 0.15 else "BEARISH" if avg < -0.15 else "NEUTRAL"}
    _bias(view)
    return view


def _bias(view: dict) -> None:
    """Rule-based macro bias. Gold falls when real-rate proxies (yields) and the dollar rise."""
    y = (view.get("us10y") or {}).get("trend")
    s = (view.get("usd_sentiment") or {}).get("label")
    usd_score, notes = 0, []
    if y == "UP":
        usd_score += 1; notes.append(f"عائد السندات 10 سنوات صاعد ({view['us10y']['change_20d']:+.2f} خلال 20 جلسة)")
    elif y == "DOWN":
        usd_score -= 1; notes.append(f"عائد السندات 10 سنوات هابط ({view['us10y']['change_20d']:+.2f} خلال 20 جلسة)")
    if s == "BULLISH":
        usd_score += 1; notes.append("مزاج الأخبار إيجابي للدولار")
    elif s == "BEARISH":
        usd_score -= 1; notes.append("مزاج الأخبار سلبي للدولار")
    if usd_score == 0:
        return
    usd_up = usd_score > 0
    for m in METALS:
        view["bias"][m] = "SELL" if usd_up else "BUY"
        view["notes"][m] = [("الماكرو ضد الذهب: " if usd_up else "الماكرو يدعم الذهب: ") + "، ".join(notes)]
    for p in ("EURUSD", "GBPUSD", "AUDUSD", "NZDUSD"):
        view["bias"][p] = "SELL" if usd_up else "BUY"
        view["notes"][p] = ["الماكرو: " + "، ".join(notes)]
    for p in ("USDJPY", "USDCAD", "USDCHF"):
        view["bias"][p] = "BUY" if usd_up else "SELL"
        view["notes"][p] = ["الماكرو: " + "، ".join(notes)]
    if y in ("UP", "DOWN"):
        for i in INDICES:
            view["bias"][i] = "SELL" if y == "UP" else "BUY"
            view["notes"][i] = [notes[0]]
