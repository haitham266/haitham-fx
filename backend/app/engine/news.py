"""Economic-calendar logic: which events affect which instrument, and news blackouts."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

# Currencies whose data moves each instrument. Metals, US indices and BTC are USD-driven.
_SPECIAL = {
    "XAUUSD": ("USD",), "XAGUSD": ("USD",), "NAS100": ("USD",), "US500": ("USD",),
    "US30": ("USD",), "BTCUSD": ("USD",), "ETHUSD": ("USD",), "USOIL": ("USD",),
    "UKOIL": ("USD", "GBP"), "GER40": ("EUR",), "UK100": ("GBP",), "JPN225": ("JPY", "USD"),
}

# High-impact keywords used when a feed does not supply an impact level.
HIGH_IMPACT_KEYWORDS = (
    "non-farm", "nonfarm", "nfp", "cpi", "pce", "fomc", "interest rate", "rate decision",
    "gdp", "unemployment", "employment change", "powell", "ecb press", "boe", "boj",
)


@dataclass(frozen=True)
class EconomicEvent:
    time: datetime          # UTC
    currency: str
    title: str
    impact: str             # HIGH | MEDIUM | LOW
    source: str
    actual: str | None = None
    forecast: str | None = None
    previous: str | None = None

    def to_dict(self) -> dict:
        return {"time": self.time.isoformat(), "currency": self.currency, "title": self.title,
                "impact": self.impact, "source": self.source, "actual": self.actual,
                "forecast": self.forecast, "previous": self.previous}


def currencies_for(symbol: str) -> tuple[str, ...]:
    s = symbol.upper()
    if s in _SPECIAL:
        return _SPECIAL[s]
    if len(s) == 6 and s.isalpha():
        return (s[:3], s[3:])
    return ("USD",)


def infer_impact(title: str, given: str | None) -> str:
    if given:
        g = given.upper()
        if g.startswith("H"):
            return "HIGH"
        if g.startswith("M"):
            return "MEDIUM"
        return "LOW"
    t = title.lower()
    return "HIGH" if any(k in t for k in HIGH_IMPACT_KEYWORDS) else "LOW"


def relevant_events(symbol: str, events: list[EconomicEvent]) -> list[EconomicEvent]:
    cur = set(currencies_for(symbol))
    return [e for e in events if e.currency.upper() in cur]


@dataclass
class NewsAssessment:
    blackout: bool
    score: float              # out of 10
    notes: list[str]
    upcoming: list[EconomicEvent]


def assess(symbol: str, events: list[EconomicEvent], now: datetime,
           minutes_before: int = 30, minutes_after: int = 30, horizon_hours: int = 24) -> NewsAssessment:
    rel = relevant_events(symbol, events)
    before, after = timedelta(minutes=minutes_before), timedelta(minutes=minutes_after)
    notes: list[str] = []
    blackout = False
    upcoming = sorted([e for e in rel if now - after <= e.time <= now + timedelta(hours=horizon_hours)],
                      key=lambda e: e.time)
    for e in upcoming:
        if e.impact == "HIGH" and e.time - before <= now <= e.time + after:
            blackout = True
            notes.append(f"حظر أخبار: {e.title} ({e.currency}) {e.time:%H:%M} UTC")
    high_soon = [e for e in upcoming if e.impact == "HIGH" and e.time > now]
    med_soon = [e for e in upcoming if e.impact == "MEDIUM" and e.time > now
                and e.time - now <= timedelta(hours=4)]
    if blackout:
        score = 0.0
    elif any(e.time - now <= timedelta(hours=4) for e in high_soon):
        score = 3.0
        notes.append("خبر عالي التأثير خلال 4 ساعات")
    elif high_soon:
        score = 6.0
        notes.append("خبر عالي التأثير خلال 24 ساعة")
    elif med_soon:
        score = 8.0
        notes.append("خبر متوسط التأثير قريب")
    else:
        score = 10.0
    return NewsAssessment(blackout, score, notes, upcoming)
