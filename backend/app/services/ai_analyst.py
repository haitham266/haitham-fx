"""AI analyst layer (Claude API).

Division of labour — this is what keeps the AI useful instead of dangerous:
  * The rule engine computes every number (entry, stop, targets, levels, score parts).
  * The AI reads the engine's facts + macro (yields, Fed, CPI, dollar, headlines, sessions)
    and returns a bounded verdict: CONFIRM / DOWNGRADE / REJECT, a score adjustment in
    [-20, +5], and an Arabic explanation. It can never change prices or invent levels.
  * Results are cached per setup (one paid call per new signal) and per symbol brief.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone

from . import llm
from ..db.database import Database, iso, parse_iso

log = logging.getLogger(__name__)

MAX_DOWN, MAX_UP = -20.0, 5.0
VERDICTS = {"CONFIRM", "DOWNGRADE", "REJECT"}

SYSTEM = """أنت محلل أسواق مؤسسي متخصص في الذهب والعملات. تعمل كمراجع ثانٍ لمحرك تحليل فني آلي.
القواعد الصارمة:
- لا تخترع أي سعر أو مستوى أو خبر أو رقم. استخدم فقط الحقائق في JSON.
- لا تغيّر الدخول أو الوقف أو الأهداف؛ أنت تحكم على جودة الفكرة فقط.
- قيّم: توافق الاتجاه على الأطر، الماكرو (عوائد السندات 10 سنوات، الفائدة، التضخم، الدولار DXY، مزاج الأخبار)،
  التوقيت (الجلسة، Kill Zone، الجلسة الآسيوية)، قرب الأخبار عالية التأثير، وجودة نسبة العائد للمخاطرة.
- كن متحفظًا: عند تعارض الفني مع الماكرو اختر DOWNGRADE. استخدم REJECT عند تعارض قوي أو مخاطر أخبار واضحة.
- اكتب بالعربية الفصحى المختصرة.
أجب بـ JSON فقط بدون أي نص آخر."""

REVIEW_FORMAT = """أعد JSON بهذا الشكل بالضبط:
{"verdict": "CONFIRM|DOWNGRADE|REJECT", "adjustment": رقم بين -20 و 5, "confidence": "LOW|MEDIUM|HIGH",
 "summary": "جملتان تشرحان الحكم", "drivers": ["عامل داعم", "..."], "risks": ["خطر", "..."],
 "watch": "ما الذي يجب مراقبته قبل الدخول"}"""

BRIEF_FORMAT = """أعد JSON بهذا الشكل بالضبط:
{"bias": "BULLISH|BEARISH|NEUTRAL", "confidence": "LOW|MEDIUM|HIGH",
 "headline": "عنوان من سطر واحد", "summary": "فقرة من 3-5 جمل",
 "technical": "خلاصة الفني متعدد الأطر", "macro": "خلاصة الماكرو والدولار والعوائد",
 "levels_to_watch": ["مستوى مع سبب", "..."], "scenarios": {"bullish": "...", "bearish": "..."},
 "risks": ["...", "..."]}"""


def ensure_tables(db: Database) -> None:
    db.run("""CREATE TABLE IF NOT EXISTS ai_reviews (setup_key TEXT PRIMARY KEY, payload TEXT NOT NULL,
              model TEXT, created_at TEXT NOT NULL)""")
    db.run("""CREATE TABLE IF NOT EXISTS ai_briefs (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL,
              payload TEXT NOT NULL, model TEXT, created_at TEXT NOT NULL)""")


def enabled(ai_settings: dict) -> bool:
    return llm.configured() and bool(ai_settings.get("enabled", True))


def extract_json(text: str) -> dict:
    """Parse the first JSON object in the model output (tolerates ```json fences)."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in model output")
    return json.loads(m.group(0))


def validate_review(raw: dict) -> dict:
    verdict = str(raw.get("verdict", "")).upper()
    if verdict not in VERDICTS:
        raise ValueError(f"bad verdict {verdict!r}")
    try:
        adj = float(raw.get("adjustment", 0))
    except (TypeError, ValueError):
        adj = 0.0
    adj = max(MAX_DOWN, min(MAX_UP, adj))
    if verdict == "CONFIRM":
        adj = max(adj, 0.0)
    elif verdict == "DOWNGRADE":
        adj = min(adj, -3.0)
    else:
        adj = min(adj, -10.0)
    as_list = lambda v: [str(x) for x in v][:5] if isinstance(v, list) else []
    return {"verdict": verdict, "adjustment": round(adj, 1),
            "confidence": str(raw.get("confidence", "MEDIUM")).upper()[:6],
            "summary": str(raw.get("summary", ""))[:800], "drivers": as_list(raw.get("drivers")),
            "risks": as_list(raw.get("risks")), "watch": str(raw.get("watch", ""))[:400]}


async def _call(prompt: str, max_tokens: int = 1500) -> tuple[str, str]:
    return await llm.complete(SYSTEM, prompt, max_tokens)


def _compact_analysis(a: dict) -> dict:
    keep = ("symbol", "as_of", "bias", "bias_strength", "timeframes", "levels", "liquidity", "zones",
            "news", "session", "kill_zone", "asian_range", "round_levels", "dollar")
    out = {k: a.get(k) for k in keep if k in a}
    out["levels"] = (out.get("levels") or [])[:12]
    return out


def _compact_macro(m: dict) -> dict:
    out = {k: m.get(k) for k in ("us10y", "fed_funds", "cpi_yoy", "usd_sentiment", "bias", "notes")}
    out["headlines"] = [{"time": h["time"], "title": h["title"], "source": h.get("source"),
                         "sentiment": h.get("label") or h.get("sentiment")} for h in (m.get("headlines") or [])[:10]]
    return out


async def review_signal(db: Database, signal: dict, analysis: dict, macro: dict) -> dict | None:
    """Cached per setup_key. Returns the validated review or None on failure."""
    ensure_tables(db)
    row = db.one("SELECT payload FROM ai_reviews WHERE setup_key=?", (signal["setup_key"],))
    if row:
        return json.loads(row["payload"])
    facts = {"signal": {k: signal.get(k) for k in (
        "symbol", "direction", "timeframe", "status", "market_price", "entry", "stop_loss", "take_profits",
        "risk_reward", "score", "reasons", "warnings", "zone", "data_as_of")},
        "analysis": _compact_analysis(analysis), "macro": _compact_macro(macro)}
    prompt = ("راجع هذه التوصية واحكم عليها.\n" + REVIEW_FORMAT + "\nالحقائق:\n"
              + json.dumps(facts, ensure_ascii=False, default=str))
    try:
        text, model = await _call(prompt, 1200)
        review = validate_review(extract_json(text))
    except Exception as e:  # network, quota, malformed output -> no AI verdict, engine result stands
        log.warning("AI review failed for %s: %s", signal.get("setup_key"), e)
        return None
    review["model"] = model
    review["created_at"] = iso(datetime.now(timezone.utc))
    db.run("INSERT OR REPLACE INTO ai_reviews(setup_key, payload, model, created_at) VALUES (?,?,?,?)",
           (signal["setup_key"], json.dumps(review, ensure_ascii=False), model, review["created_at"]))
    return review


async def brief(db: Database, symbol: str, analysis: dict, macro: dict, open_signals: list[dict],
                min_interval: timedelta = timedelta(minutes=60), force: bool = False) -> dict | None:
    ensure_tables(db)
    last = latest_brief(db, symbol)
    now = datetime.now(timezone.utc)
    if last and not force and now - parse_iso(last["created_at"]) < min_interval:
        return last
    facts = {"analysis": _compact_analysis(analysis), "macro": _compact_macro(macro),
             "open_signals": [{k: s.get(k) for k in ("direction", "timeframe", "status", "entry", "stop_loss",
                                                       "tp1", "grade", "score")} for s in open_signals[:5]]}
    prompt = (f"اكتب رأيك التحليلي الحالي في {symbol} للمتداول اليومي.\n" + BRIEF_FORMAT +
              "\nالحقائق:\n" + json.dumps(facts, ensure_ascii=False, default=str))
    try:
        text, model = await _call(prompt, 1800)
        raw = extract_json(text)
    except Exception as e:
        log.warning("AI brief failed for %s: %s", symbol, e)
        return last
    payload = {"symbol": symbol, "bias": str(raw.get("bias", "NEUTRAL")).upper(),
               "confidence": str(raw.get("confidence", "MEDIUM")).upper(),
               "headline": str(raw.get("headline", ""))[:200], "summary": str(raw.get("summary", ""))[:1500],
               "technical": str(raw.get("technical", ""))[:1000], "macro": str(raw.get("macro", ""))[:1000],
               "levels_to_watch": [str(x) for x in raw.get("levels_to_watch") or []][:8],
               "scenarios": {k: str(v)[:600] for k, v in (raw.get("scenarios") or {}).items()
                             if k in ("bullish", "bearish")},
               "risks": [str(x) for x in raw.get("risks") or []][:6],
               "data_as_of": analysis.get("as_of"), "model": model, "created_at": iso(now)}
    db.run("INSERT INTO ai_briefs(symbol, payload, model, created_at) VALUES (?,?,?,?)",
           (symbol, json.dumps(payload, ensure_ascii=False), model, payload["created_at"]))
    return payload


def latest_brief(db: Database, symbol: str) -> dict | None:
    ensure_tables(db)
    r = db.one("SELECT payload FROM ai_briefs WHERE symbol=? ORDER BY id DESC LIMIT 1", (symbol.upper(),))
    return json.loads(r["payload"]) if r else None


def get_review(db: Database, setup_key: str) -> dict | None:
    ensure_tables(db)
    r = db.one("SELECT payload FROM ai_reviews WHERE setup_key=?", (setup_key,))
    return json.loads(r["payload"]) if r else None
