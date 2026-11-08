"""Daily Arabic market report.

Facts (trends, levels, signals, news, risk) are computed by the engine; the text is produced
either by a deterministic Arabic template or — if ANTHROPIC_API_KEY is set — by Claude, which is
instructed to write ONLY from the supplied facts. Any AI failure falls back to the template.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta

from ..config import settings as env
from ..db import repo
from ..db.database import Database
from ..engine.models import Timeframe

log = logging.getLogger(__name__)

TREND_AR = {"UP": "صاعد", "DOWN": "هابط", "RANGE": "عرضي", None: "غير محدد"}
STATUS_AR = {"CONFIRMED": "مؤكدة", "PENDING": "تنتظر التأكيد", "WATCH": "مراقبة", "ACTIVE": "مفعّلة"}


def build_facts(db: Database, now: datetime) -> dict:
    analyses = repo.list_analyses(db)
    open_sigs = repo.list_signals(db, statuses=["CONFIRMED", "PENDING", "ACTIVE"], since=now - timedelta(days=3))
    events = [e for e in repo.upcoming_events(db, now, days=2) if e.impact in ("HIGH", "MEDIUM")]
    rs = repo.get_settings(db)["risk"]
    assets = []
    as_of = None
    sources = set()
    for a in analyses:
        p = a["payload"]
        tfs = p.get("timeframes", {})
        sources.update(p.get("data_meta", {}).get("sources", []))
        as_of = max(as_of or a["as_of"], a["as_of"])
        levels = sorted(p.get("levels", []), key=lambda lv: -lv.get("strength", 1))[:6]
        assets.append({
            "symbol": a["symbol"], "bias": p.get("bias"),
            "trends": {tf: v["trend"] for tf, v in tfs.items()},
            "close": (min(tfs.items(), key=lambda kv: Timeframe(kv[0]).minutes)[1]["close"] if tfs else None),
            "levels": [{"kind": lv["kind"], "price": lv["price"]} for lv in levels],
            "liquidity": p.get("liquidity", [])[:4],
            "stale": p.get("data_meta", {}).get("stale_timeframes", []),
        })

    def card(s):
        return {"symbol": s["symbol"], "direction": s["direction"], "timeframe": s["timeframe"],
                "status": s["status"], "grade": s["grade"], "score": s["score"], "entry": s["entry"],
                "stop_loss": s["stop_loss"], "tp": [s["tp1"], s["tp2"], s["tp3"]],
                "rr": s["payload"].get("risk_reward"), "reasons": s["payload"].get("reasons", [])[:3]}

    buys = [card(s) for s in open_sigs if s["direction"] == "BUY"][:5]
    sells = [card(s) for s in open_sigs if s["direction"] == "SELL"][:5]
    return {
        "generated_at": now.isoformat(), "data_as_of": as_of, "sources": sorted(sources),
        "assets": assets, "buys": buys, "sells": sells,
        "pending": [c for c in buys + sells if c["status"] == "PENDING"],
        "news": [e.to_dict() for e in events][:12],
        "risk": {"capital": rs["capital"], "risk_per_trade": rs["risk_per_trade"],
                 "max_trades_per_day": rs["max_trades_per_day"], "max_daily_loss": rs["max_daily_loss"]},
    }


def render_template(f: dict) -> str:
    L = [f"# التقرير اليومي — TRADER INTELLIGENCE",
         f"*آخر تحديث للبيانات: {f['data_as_of'] or 'غير متوفر'} UTC — المصدر: {', '.join(f['sources']) or 'لا يوجد'}*", ""]
    if not f["assets"]:
        L += ["لا توجد بيانات أسعار متاحة حاليًا. تحقق من إعداد مزود البيانات."]
        return "\n".join(L)
    L += ["## 1. ملخص حالة الأسواق"]
    for a in f["assets"]:
        tr = " | ".join(f"{k}: {TREND_AR.get(v, v)}" for k, v in a["trends"].items())
        bias = {"BUY": "ميل للشراء", "SELL": "ميل للبيع"}.get(a["bias"], "بدون اتجاه واضح")
        warn = f" ⚠️ بيانات قديمة ({', '.join(a['stale'])})" if a["stale"] else ""
        L.append(f"- **{a['symbol']}** ({a['close']}): {bias} — {tr}{warn}")
    gold = next((a for a in f["assets"] if a["symbol"] == "XAUUSD"), None)
    L += ["", "## 2. اتجاه الذهب"]
    if gold:
        L.append(f"الانحياز: {({'BUY': 'صاعد', 'SELL': 'هابط'}).get(gold['bias'], 'محايد')}. "
                 + "، ".join(f"{k} {TREND_AR.get(v, v)}" for k, v in gold["trends"].items()))
        if gold["levels"]:
            L.append("المستويات الرئيسية: " + "، ".join(f"{lv['kind']} {lv['price']:g}" for lv in gold["levels"]))
    else:
        L.append("الذهب غير مفعّل أو لا تتوفر بياناته.")
    L += ["", "## 3. أهم الأزواج"]
    ranked = sorted(f["assets"], key=lambda a: (a["bias"] is None, a["symbol"]))
    for a in ranked[:5]:
        if a["symbol"] != "XAUUSD":
            L.append(f"- {a['symbol']}: {({'BUY': 'ميل صاعد', 'SELL': 'ميل هابط'}).get(a['bias'], 'محايد')}")

    def cards(title, items):
        L.extend(["", title])
        if not items:
            L.append("لا توجد فرص مستوفية للشروط حاليًا.")
        for c in items:
            tps = " / ".join(f"{t:g}" for t in c["tp"] if t is not None)
            L.append(f"- **{c['symbol']} {c['timeframe']}** [{c['grade']} – {c['score']:.0f}/100، "
                     f"{STATUS_AR.get(c['status'], c['status'])}]: دخول {c['entry']:g}، وقف {c['stop_loss']:g}، أهداف {tps}")
            if c["reasons"]:
                L.append(f"  - السبب: {'؛ '.join(c['reasons'])}")
    cards("## 4. أفضل فرص الشراء", f["buys"])
    cards("## 5. أفضل فرص البيع", f["sells"])
    L += ["", "## 6. الأخبار المهمة"]
    if not f["news"]:
        L.append("لا توجد أخبار عالية/متوسطة التأثير خلال 48 ساعة.")
    for e in f["news"]:
        L.append(f"- {e['time'][:16].replace('T', ' ')} UTC — {e['currency']} — {e['title']} "
                 f"({'عالي' if e['impact'] == 'HIGH' else 'متوسط'})"
                 + (f" توقع {e['forecast']}" if e.get("forecast") else ""))
    L += ["", "## 7. مستويات الدعم والمقاومة"]
    for a in f["assets"]:
        if a["levels"]:
            L.append(f"- {a['symbol']}: " + "، ".join(f"{lv['kind']} {lv['price']:g}" for lv in a["levels"]))
    L += ["", "## 8. صفقات تنتظر التأكيد"]
    L += [f"- {c['symbol']} {('شراء' if c['direction'] == 'BUY' else 'بيع')} عند {c['entry']:g}" for c in f["pending"]] \
        or ["لا يوجد."]
    r = f["risk"]
    L += ["", "## 9. إدارة المخاطر",
          f"- المخاطرة لكل صفقة: {r['risk_per_trade']} دولار من رأس مال {r['capital']:,} (≈{r['risk_per_trade'] / r['capital'] * 100:.2f}%).",
          f"- الحد الأقصى: {r['max_trades_per_day']} صفقات يوميًا، وخسارة يومية {r['max_daily_loss']} دولار.",
          "- لا تفتح صفقتين على أصلين مرتبطين بنفس الاتجاه (مثل EURUSD وGBPUSD) دون تقليل الحجم.",
          "- تجنب الدخول قبل الأخبار عالية التأثير بـ30 دقيقة وبعدها.",
          "", "> هذا التقرير تحليل فني آلي وليس نصيحة استثمارية. التقييمات داخلية وليست احتمالات ربح مضمونة."]
    return "\n".join(L)


PROMPT = """أنت محلل أسواق مالية. اكتب تقريرًا يوميًا احترافيًا باللغة العربية بصيغة Markdown بالأقسام التسعة:
1 ملخص حالة الأسواق، 2 اتجاه الذهب، 3 أهم الأزواج، 4 أفضل فرص الشراء، 5 أفضل فرص البيع، 6 الأخبار المهمة،
7 مستويات الدعم والمقاومة، 8 الصفقات التي تنتظر التأكيد، 9 توصيات إدارة المخاطر.
قواعد صارمة:
- استخدم فقط الأرقام والحقائق الموجودة في JSON أدناه. لا تخترع أي سعر أو مستوى أو خبر أو نسبة.
- إذا كان قسم فارغًا فاذكر ذلك صراحة.
- اذكر وقت آخر تحديث للبيانات ومصدرها في أول التقرير.
- لا تَعِد بالربح؛ التقييمات داخلية. اختم بتنبيه أن هذا ليس نصيحة استثمارية.
JSON:
"""


async def render_ai(facts: dict) -> str:
    import httpx
    async with httpx.AsyncClient(timeout=90) as c:
        r = await c.post("https://api.anthropic.com/v1/messages", headers={
            "x-api-key": env.anthropic_api_key, "anthropic-version": "2023-06-01",
            "content-type": "application/json"}, json={
            "model": env.anthropic_model, "max_tokens": 4000,
            "messages": [{"role": "user", "content": PROMPT + json.dumps(facts, ensure_ascii=False)}]})
        r.raise_for_status()
        data = r.json()
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()


async def generate(db: Database, now: datetime, kind: str = "manual") -> dict:
    facts = build_facts(db, now)
    use_ai = repo.get_settings(db)["report"]["use_ai"] and bool(env.anthropic_api_key)
    generator, content = "template", None
    if use_ai and facts["assets"]:
        try:
            content = await render_ai(facts)
            generator = "claude"
        except Exception as e:  # network/quota — never block the report
            log.warning("AI report failed, using template: %s", e)
    if not content:
        content = render_template(facts)
    as_of = datetime.fromisoformat(facts["data_as_of"]) if facts["data_as_of"] else None
    rid = repo.save_report(db, kind, "ar", generator, content, facts, as_of)
    return {"id": rid, "generator": generator, "content": content, "data_as_of": facts["data_as_of"],
            "sources": facts["sources"], "created_at": now.isoformat()}
