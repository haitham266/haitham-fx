"""Economic calendar source.

Default: the public weekly JSON export published by Forex Factory for its calendar widgets
(nfs.faireconomy.media). It has title, currency, time, impact, forecast and previous values.
The URL is configurable (CALENDAR_URL) and the parser is isolated so another licensed source
(e.g. a paid calendar API) can replace it without touching the rest of the app.
"""
from __future__ import annotations

from datetime import datetime, timezone

from ..engine.news import EconomicEvent, infer_impact
from .base import ProviderError

SOURCE = "Forex Factory calendar export"


def parse_ff(payload) -> list[EconomicEvent]:
    if not isinstance(payload, list):
        raise ProviderError("calendar payload is not a list")
    out = []
    for e in payload:
        try:
            t = datetime.fromisoformat(e["date"]).astimezone(timezone.utc)
        except (KeyError, ValueError):
            continue
        impact = e.get("impact") or ""
        if impact.lower() in ("holiday", "non-economic"):
            impact_n = "LOW"
        else:
            impact_n = infer_impact(e.get("title", ""), impact)
        out.append(EconomicEvent(t, (e.get("country") or "").upper(), e.get("title", "").strip(),
                                 impact_n, SOURCE, e.get("actual") or None,
                                 e.get("forecast") or None, e.get("previous") or None))
    return out


async def fetch_calendar(url: str, client=None) -> list[EconomicEvent]:
    import httpx
    own = client is None
    client = client or httpx.AsyncClient(timeout=20, headers={"User-Agent": "TraderIntelligence/1.0"})
    try:
        r = await client.get(url)
        if r.status_code >= 400:
            raise ProviderError(f"calendar HTTP {r.status_code}")
        return parse_ff(r.json())
    except ProviderError:
        raise
    except Exception as e:
        raise ProviderError(f"calendar fetch failed: {e}") from e
    finally:
        if own:
            await client.aclose()
