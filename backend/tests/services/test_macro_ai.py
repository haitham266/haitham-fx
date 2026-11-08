import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest

from app.db.database import Database
from app.engine.models import Direction
from app.providers.base import ProviderError
from app.providers.macro import parse_av_news, parse_av_series, parse_fmp_news, parse_fmp_treasury
from app.services import ai_analyst
from app.services.macro import MacroService, build_view

UTC = timezone.utc
NOW = datetime(2026, 11, 9, 12, tzinfo=UTC)


def yields(start, end, n=30):
    # newest first
    step = (end - start) / (n - 1)
    return [((NOW - timedelta(days=i)).date().isoformat(), round(end - i * step, 3)) for i in range(n)]


def test_av_series_parse_and_rate_limit_message():
    s = parse_av_series({"name": "10-Year", "data": [{"date": "2026-11-05", "value": "4.10"},
                                                      {"date": "2026-11-06", "value": "4.15"},
                                                      {"date": "2026-11-04", "value": "."}]})
    assert s[0] == ("2026-11-06", 4.15) and len(s) == 2
    with pytest.raises(ProviderError):
        parse_av_series({"Information": "We have detected your API key ... 25 requests per day"})


def test_av_news_parse():
    items = parse_av_news({"feed": [{"title": "Fed holds", "time_published": "20261108T130000", "source": "Reuters",
                                     "url": "u", "overall_sentiment_score": 0.2, "overall_sentiment_label": "Somewhat-Bullish",
                                     "ticker_sentiment": [{"ticker": "FOREX:USD", "ticker_sentiment_score": "0.31"}]}]})
    assert items[0]["ticker_sentiment"]["FOREX:USD"] == 0.31


def test_fmp_parsers():
    assert parse_fmp_treasury([{"date": "2026-11-06", "year10": 4.2}])[0] == ("2026-11-06", 4.2)
    n = parse_fmp_news([{"publishedDate": "2026-11-08 10:00:00", "title": "Gold rises", "publisher": "X", "url": "u"}])
    assert n[0]["title"] == "Gold rises"


def test_macro_bias_yields_up_and_usd_bullish_is_against_gold():
    news = [{"time": (NOW - timedelta(hours=h)).isoformat(), "title": f"t{h}", "source": "s", "url": "",
             "sentiment": 0.3, "label": "Bullish", "ticker_sentiment": {"FOREX:USD": 0.3}} for h in range(3)]
    v = build_view({"us10y": yields(4.0, 4.4), "av_news": news, "cpi": [("2026-10-01", 320.0)] + [("x", 310.0)] * 12},
                   NOW)
    assert v["us10y"]["trend"] == "UP" and v["usd_sentiment"]["label"] == "BULLISH"
    assert v["bias"]["XAUUSD"] == "SELL" and v["bias"]["EURUSD"] == "SELL" and v["bias"]["USDJPY"] == "BUY"
    assert v["cpi_yoy"]["value"] == pytest.approx(3.23, abs=0.01)
    calm = build_view({"us10y": yields(4.0, 4.05)}, NOW)
    assert calm["bias"] == {}


class FakeClient:
    def __init__(self):
        self.calls = []

    async def av(self, function, **p):
        self.calls.append(function)
        if function == "NEWS_SENTIMENT":
            return {"feed": []}
        return {"data": [{"date": "2026-11-06", "value": "4.1"}]}

    async def fmp(self, path, **p):
        self.calls.append(path)
        raise ProviderError("not on plan")


def test_macro_service_respects_ttl_and_survives_failures():
    db = Database(":memory:")
    c = FakeClient()
    svc = MacroService(db, c, spacing=0)
    r1 = asyncio.run(svc.refresh(NOW))
    assert r1["us10y"] == "ok" and "fmp_news" not in r1, "FMP news is off (402 on free plan)"
    n = len(c.calls)
    asyncio.run(svc.refresh(NOW + timedelta(minutes=10)))
    assert len(c.calls) == n, "nothing is due again within TTL"
    snap = svc.snapshot(NOW)
    assert snap["us10y"]["value"] == 4.1 and not snap["errors"]


class FlakyClient(FakeClient):
    async def av(self, function, **p):
        self.calls.append(function)
        if function == "CPI":
            raise ProviderError("Please consider spreading out your free API requests")
        return {"feed": []} if function == "NEWS_SENTIMENT" else {"data": [{"date": "2026-11-06", "value": "4.1"}]}


def test_failed_macro_series_retries_after_10_minutes_not_ttl():
    db = Database(":memory:")
    c = FlakyClient()
    svc = MacroService(db, c, spacing=0)
    asyncio.run(svc.refresh(NOW))
    assert "cpi" in svc.snapshot(NOW)["errors"]
    asyncio.run(svc.refresh(NOW + timedelta(minutes=5)))
    assert c.calls.count("CPI") == 1
    asyncio.run(svc.refresh(NOW + timedelta(minutes=11)))
    assert c.calls.count("CPI") == 2


def test_ai_review_validation_bounds_and_json_extraction():
    raw = ai_analyst.extract_json('```json\n{"verdict":"confirm","adjustment":40,"summary":"ok"}\n```')
    r = ai_analyst.validate_review(raw)
    assert r["verdict"] == "CONFIRM" and r["adjustment"] == 5
    assert ai_analyst.validate_review({"verdict": "DOWNGRADE", "adjustment": 2})["adjustment"] == -3
    assert ai_analyst.validate_review({"verdict": "REJECT", "adjustment": -99})["adjustment"] == -20
    with pytest.raises(ValueError):
        ai_analyst.validate_review({"verdict": "BUY NOW"})


def test_ai_review_is_cached_and_failures_are_harmless(monkeypatch):
    db = Database(":memory:")
    calls = []

    async def fake_call(prompt, max_tokens=1500):
        calls.append(prompt)
        return json.dumps({"verdict": "DOWNGRADE", "adjustment": -8, "summary": "الدولار صاعد"}), "test-model"

    monkeypatch.setattr(ai_analyst, "_call", fake_call)
    sig = {"setup_key": "XAUUSD:H1:BUY:OB:1", "symbol": "XAUUSD", "direction": "BUY"}
    r1 = asyncio.run(ai_analyst.review_signal(db, sig, {"symbol": "XAUUSD"}, {}))
    r2 = asyncio.run(ai_analyst.review_signal(db, sig, {"symbol": "XAUUSD"}, {}))
    assert r1 == r2 and len(calls) == 1 and r1["adjustment"] == -8

    async def boom(prompt, max_tokens=1500):
        raise RuntimeError("quota")

    monkeypatch.setattr(ai_analyst, "_call", boom)
    assert asyncio.run(ai_analyst.review_signal(db, {**sig, "setup_key": "other"}, {}, {})) is None


def test_scanner_applies_ai_reject(monkeypatch):
    """A REJECT verdict turns an actionable idea into WATCH and lowers its score."""
    from app.engine.models import Grade, Opportunity, ScoreBreakdown, SignalStatus, Timeframe
    from app.services import scanner
    db = Database(":memory:")
    opp = Opportunity("XAUUSD", Direction.BUY, Timeframe.H1, SignalStatus.PENDING, 4000, 3990, 3980, [4010, 4020, 4040],
                      ["a", "b", "c"], [1, 2, 4], ScoreBreakdown(20, 15, 15, 10, 8, 7), ["r"], ["c"], ["i"], NOW,
                      NOW + timedelta(hours=24), (3985, 3990), "k1", NOW)
    async def fake_review(db_, s, a, m):
        return {"verdict": "REJECT", "adjustment": -15, "summary": "تعارض قوي مع الماكرو"}
    monkeypatch.setattr(ai_analyst, "review_signal", fake_review)
    settings = {"scan": {"min_score_actionable": 60}}
    asyncio.run(scanner._apply_ai(db, opp, {}, {}, settings, True))
    assert opp.status is SignalStatus.WATCH and opp.score.total == 75 - 15
    assert opp.to_dict()["ai_review"]["verdict"] == "REJECT"


def test_llm_provider_selection(monkeypatch):
    from app.config import settings as env
    from app.services import llm
    monkeypatch.setattr(env, "ai_provider", "groq"); monkeypatch.setattr(env, "ai_api_key", "k")
    monkeypatch.setattr(env, "ai_model", None); monkeypatch.setattr(env, "anthropic_api_key", None)
    assert llm.configured() and llm.model() == "llama-3.3-70b-versatile"
    monkeypatch.setattr(env, "ai_api_key", None)
    assert not llm.configured()
    monkeypatch.setattr(env, "ai_provider", ""); monkeypatch.setattr(env, "anthropic_api_key", "x")
    assert llm.provider() == "anthropic" and llm.configured()
    monkeypatch.setattr(env, "ai_provider", "gemini"); monkeypatch.setattr(env, "ai_api_key", "g")
    monkeypatch.setattr(env, "ai_model", "gemini-custom")
    assert llm.model() == "gemini-custom"
