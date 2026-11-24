"""REST API consumed by the Android app. OpenAPI docs are served at /docs."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from .security import require_admin, require_user
from ..db import repo
from ..engine.models import Direction, Timeframe
from ..engine.risk import ConversionError, OpenPosition, check_limits, position_size, return_correlation
from ..providers.registry import candidates_for
from ..providers.symbols import ALL_TFS
from ..services import performance as perf
from ..services import reports
from ..services.market_data import DataUnavailable

router = APIRouter(prefix="/api")


def state(request: Request):
    return request.app.state.app


# every existing route requires a logged-in user (Bearer) or the legacy X-API-Key;
# mutating/admin routes use require_admin instead (see below)
auth = require_user


def now() -> datetime:
    return datetime.now(timezone.utc)


def signal_out(s: dict) -> dict:
    p = s["payload"]
    return {
        "id": s["id"], "symbol": s["symbol"], "direction": s["direction"], "timeframe": s["timeframe"],
        "status": s["status"], "grade": s["grade"], "score": s["score"],
        "market_price": s["market_price"], "entry": s["entry"], "stop_loss": s["stop_loss"],
        "take_profits": [t for t in (s["tp1"], s["tp2"], s["tp3"]) if t is not None],
        "tp_sources": p.get("tp_sources", []), "risk_reward": p.get("risk_reward", []),
        "score_breakdown": p.get("score"), "reasons": p.get("reasons", []),
        "confirmation_conditions": p.get("confirmation_conditions", []),
        "invalidation_conditions": p.get("invalidation_conditions", []),
        "warnings": p.get("warnings", []), "zone": p.get("zone"), "ai_review": p.get("ai_review"),
        "issued_at": s["issued_at"], "expires_at": s["expires_at"], "updated_at": s["updated_at"],
        "data_as_of": p.get("data_as_of"), "data_source": s["data_source"],
        "filled_at": s["filled_at"], "closed_at": s["closed_at"], "result_r": s["result_r"],
        "result_money": s["result_money"], "tps_hit": s["tps_hit"],
        # which named strategy ("method") issued this signal + per-target hit flags so the
        # app can draw a checkmark on each achieved target
        "strategy": p.get("strategy", "smc_zones"),
        "targets_hit": ((s.get("track_state") or {}).get("hits")
                        or p.get("targets_hit") or []),
    }


# ------------------------------------------------------------------ health / status
@router.get("/health")
def health(st=Depends(state)):
    return {"ok": True, "time": now().isoformat(), "last_scan": st.last_scan,
            "providers": repo.provider_status(st.db),
            "configured_providers": [p.name for p in st.providers if p.configured()],
            "jobs": {"last_run": getattr(st.scheduler, "last_run", {}),
                     "errors": getattr(st.scheduler, "last_error", {})},
            "execution": "disabled — analysis and recommendations only"}


# ------------------------------------------------------------------ dashboard
@router.get("/dashboard", dependencies=[Depends(auth)])
def dashboard(st=Depends(state)):
    t = now()
    start = t.replace(hour=0, minute=0, second=0, microsecond=0)
    today = repo.list_signals(st.db, since=start, limit=1000)
    actionable = [s for s in today if s["status"] in ("CONFIRMED", "PENDING", "ACTIVE")]
    live = repo.list_signals(st.db, statuses=["CONFIRMED", "PENDING", "ACTIVE"], limit=50)
    from ..engine.freshness import market_closed
    analyses = repo.list_analyses(st.db)
    last_update = max((a["created_at"] for a in analyses), default=None)
    data_as_of = max((a["as_of"] for a in analyses), default=None)
    return {
        "market": {"fx_open": not market_closed(t, "fx"), "crypto_open": True, "time": t.isoformat()},
        "today": {"total": len(actionable),
                  "buy": sum(s["direction"] == "BUY" for s in actionable),
                  "sell": sum(s["direction"] == "SELL" for s in actionable),
                  "watch": sum(s["status"] == "WATCH" for s in today)},
        "strongest": signal_out(live[0]) if live else None,
        "performance_30d": perf.performance(st.db, t, days=30),
        "last_update": last_update, "data_as_of": data_as_of,
        "biases": [{"symbol": a["symbol"], "bias": a["payload"].get("bias"),
                    "stale": a["payload"].get("data_meta", {}).get("stale_timeframes", [])} for a in analyses],
    }


# ------------------------------------------------------------------ strategies (methods)
@router.get("/strategies", dependencies=[Depends(auth)])
def strategies(st=Depends(state)):
    """Named signal strategies the app shows as separate method pages/tabs."""
    from ..engine.detector import STRATEGY_REGISTRY
    cfg = repo.get_settings(st.db)["strategy"]
    enabled = list(cfg["enabled"])
    names = cfg.get("display_names", {})
    return {"methods": [{"key": key, "name": names.get(key, key), "enabled": key in enabled,
                         "description": desc,
                         "params": cfg.get(key, {})}
                        for key, desc in STRATEGY_REGISTRY.items()]}


# ------------------------------------------------------------------ opportunities
@router.get("/opportunities", dependencies=[Depends(auth)])
def opportunities(symbol: Optional[str] = None, direction: Optional[Literal["BUY", "SELL"]] = None,
                  grade: Optional[str] = Query(None, description="comma separated, e.g. A+,A"),
                  timeframe: Optional[str] = None,
                  status: Optional[str] = Query(None, description="comma separated statuses"),
                  days: int = 3, limit: int = 200, st=Depends(state)):
    statuses = status.split(",") if status else ["CONFIRMED", "PENDING", "WATCH", "ACTIVE"]
    rows = repo.list_signals(st.db, symbol=symbol, direction=direction, statuses=statuses,
                             grades=grade.split(",") if grade else None, timeframe=timeframe,
                             since=now() - timedelta(days=days), limit=limit)
    return [signal_out(s) for s in rows]


@router.get("/opportunities/{signal_id}", dependencies=[Depends(auth)])
def opportunity(signal_id: int, st=Depends(state)):
    s = repo.get_signal(st.db, signal_id)
    if not s:
        raise HTTPException(404, "not found")
    out = signal_out(s)
    out["events"] = repo.signal_events(st.db, signal_id)
    return out


@router.get("/opportunities/{signal_id}/chart", dependencies=[Depends(auth)])
def signal_chart(signal_id: int, st=Depends(state)):
    s = repo.get_signal(st.db, signal_id)
    if not s:
        raise HTTPException(404, "not found")
    chart = s["payload"].get("chart_snapshot")
    if not chart:
        return {"available": False, "reason": "snapshot_unavailable"}
    return {"available": True, **chart}


@router.get("/history", dependencies=[Depends(auth)])
def history(symbol: Optional[str] = None, days: int = 90, limit: int = 500, st=Depends(state)):
    rows = repo.list_signals(st.db, symbol=symbol, since=now() - timedelta(days=days), limit=limit, order="time")
    return [signal_out(s) for s in rows if s["status"] != "WATCH"]


@router.get("/performance", dependencies=[Depends(auth)])
def performance(days: Optional[int] = None, symbol: Optional[str] = None, asset_class: Optional[str] = None,
                st=Depends(state)):
    return perf.performance(st.db, now(), days=days, symbol=symbol, asset_class=asset_class)


@router.get("/current-setups", dependencies=[Depends(auth)])
def current_setups(st=Depends(state)):
    analysis = repo.get_analysis(st.db, "XAUUSD")
    saved = (analysis or {}).get("payload", {}).get("current_setups", {})
    return {"symbol": "XAUUSD", "setups": [{"timeframe": tf, **saved[tf]}
            for tf in ("M15", "H1", "H4") if tf in saved]}


# ------------------------------------------------------------------ analysis / chart
@router.get("/analysis", dependencies=[Depends(auth)])
def analyses(st=Depends(state)):
    return [{"symbol": a["symbol"], "as_of": a["as_of"], "updated_at": a["created_at"], **a["payload"]}
            for a in repo.list_analyses(st.db)]


@router.get("/analysis/{symbol}", dependencies=[Depends(auth)])
def analysis(symbol: str, st=Depends(state)):
    a = repo.get_analysis(st.db, symbol)
    if not a:
        raise HTTPException(404, "no analysis yet — run a scan")
    return {"symbol": a["symbol"], "as_of": a["as_of"], "updated_at": a["created_at"], **a["payload"]}


@router.get("/candles/{symbol}", dependencies=[Depends(auth)])
async def candles(symbol: str, tf: str = "H1", limit: int = 300, st=Depends(state)):
    asset = repo.get_asset(st.db, symbol)
    if not asset:
        raise HTTPException(404, "unknown asset")
    try:
        s = await st.md.series(asset, Timeframe(tf))
    except ValueError:
        raise HTTPException(400, "invalid timeframe")
    except DataUnavailable as e:
        raise HTTPException(503, str(e))
    c = s.candles
    n = min(limit, len(c))
    t = c.time[-n:].astype("int64")
    return {"symbol": asset["symbol"], "timeframe": tf, "source": s.source, "stale": s.stale,
            "fetched_at": s.fetched_at.isoformat(),
            "candles": [{"t": int(t[i]), "o": float(c.open[-n + i]), "h": float(c.high[-n + i]),
                         "l": float(c.low[-n + i]), "c": float(c.close[-n + i])} for i in range(n)]}


# ------------------------------------------------------------------ news
@router.get("/news", dependencies=[Depends(auth)])
def news(days: int = 7, impact: Optional[str] = None, currency: Optional[str] = None, st=Depends(state)):
    evs = repo.upcoming_events(st.db, now(), days)
    if impact:
        allowed = set(impact.upper().split(","))
        evs = [e for e in evs if e.impact in allowed]
    if currency:
        evs = [e for e in evs if e.currency == currency.upper()]
    from ..engine.news import currencies_for
    assets = repo.list_assets(st.db, enabled_only=True)
    out = []
    for e in evs:
        d = e.to_dict()
        d["affects"] = [a["symbol"] for a in assets if e.currency in currencies_for(a["symbol"])]
        out.append(d)
    return out


# ------------------------------------------------------------------ assets
class AssetIn(BaseModel):
    symbol: str
    display_name: Optional[str] = None
    asset_class: Optional[Literal["fx", "metal", "index", "crypto", "energy"]] = None
    enabled: Optional[bool] = None
    favorite: Optional[bool] = None
    priority: Optional[int] = None
    timeframes: Optional[list[str]] = None
    setup_timeframes: Optional[list[str]] = None
    provider_symbols: Optional[dict[str, Optional[str]]] = None
    contract_size: Optional[float] = Field(None, gt=0)
    tick_size: Optional[float] = Field(None, gt=0)
    pip_size: Optional[float] = Field(None, gt=0)
    quote_currency: Optional[str] = None
    min_lot: Optional[float] = Field(None, gt=0)
    lot_step: Optional[float] = Field(None, gt=0)
    max_lot: Optional[float] = Field(None, gt=0)
    commission_per_lot: Optional[float] = Field(None, ge=0)
    typical_spread: Optional[float] = Field(None, ge=0)
    spec_verified: Optional[bool] = None


def asset_out(a: dict, st) -> dict:
    return {**a, "enabled": bool(a["enabled"]), "favorite": bool(a["favorite"]),
            "spec_verified": bool(a["spec_verified"]),
            "data_sources": [p.name for p, _ in candidates_for(a, st.providers)]}


@router.get("/assets", dependencies=[Depends(auth)])
def assets(st=Depends(state)):
    return {"all_timeframes": ALL_TFS, "assets": [asset_out(a, st) for a in repo.list_assets(st.db)]}


@router.put("/assets", dependencies=[Depends(require_admin)])
def put_asset(body: AssetIn, st=Depends(state)):
    data = body.model_dump(exclude_none=True)
    for k in ("timeframes", "setup_timeframes"):
        if k in data:
            bad = [t for t in data[k] if t not in ALL_TFS]
            if bad or not data[k]:
                raise HTTPException(400, f"invalid {k}: {bad}")
    if "provider_symbols" in data:
        existing = (repo.get_asset(st.db, body.symbol) or {}).get("provider_symbols", {})
        data["provider_symbols"] = {**existing, **data["provider_symbols"]}
    if "quote_currency" in data:
        data["quote_currency"] = data["quote_currency"].upper()
    try:
        return asset_out(repo.upsert_asset(st.db, data), st)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.delete("/assets/{symbol}", dependencies=[Depends(require_admin)])
def delete_asset(symbol: str, st=Depends(state)):
    if not repo.delete_asset(st.db, symbol):
        raise HTTPException(404, "unknown asset")
    return {"deleted": symbol.upper()}


# ------------------------------------------------------------------ settings
# sections ordinary users may read; scan/strategy/ai/report/news config is admin-only
USER_SETTINGS_SECTIONS = ("risk", "management", "chart", "notifications")


@router.get("/settings")
def get_settings(ident=Depends(require_user), st=Depends(state)):
    s = repo.get_settings(st.db)
    if ident.is_admin:
        return s
    return {k: s[k] for k in USER_SETTINGS_SECTIONS if k in s}


@router.patch("/settings", dependencies=[Depends(require_admin)])
def patch_settings(body: dict[str, Any], st=Depends(state)):
    try:
        s = repo.update_settings(st.db, body)
    except KeyError as e:
        raise HTTPException(400, str(e))
    mg = s["management"]["partials"]
    if abs(sum(mg) - 1) > 1e-6:
        raise HTTPException(400, "management.partials must sum to 1")
    return s


# ------------------------------------------------------------------ risk
class RiskIn(BaseModel):
    symbol: str
    direction: Literal["BUY", "SELL"]
    entry: float
    stop_loss: float
    risk_amount: Optional[float] = Field(None, gt=0)


@router.post("/risk/calc", dependencies=[Depends(auth)])
async def risk_calc(body: RiskIn, st=Depends(state)):
    asset = repo.get_asset(st.db, body.symbol)
    if not asset:
        raise HTTPException(404, "unknown asset")
    rs = repo.risk_settings(st.db)
    risk_amount = body.risk_amount or rs.risk_per_trade
    if (body.entry - body.stop_loss) * (1 if body.direction == "BUY" else -1) <= 0:
        raise HTTPException(400, "stop loss is on the wrong side of entry")
    spec = repo.spec_of(asset)
    mids = await st.md.mid_prices({spec.quote_currency, rs.account_currency})
    try:
        ps = position_size(spec, body.entry, body.stop_loss, risk_amount, rs.account_currency, mids)
    except ConversionError as e:
        raise HTTPException(503, f"{e} — enable a data provider for the conversion pair")
    except ValueError as e:
        raise HTTPException(400, str(e))
    opens = [OpenPosition(j["symbol"], Direction(j["direction"]), j["risk_amount"])
             for j in repo.list_journal(st.db, open_only=True)]
    n_today, pnl_today = repo.journal_today(st.db, now())
    corr = {}
    mine = st.md._cache.get((asset["symbol"], Timeframe.H1))
    for p in opens:
        other = st.md._cache.get((p.symbol, Timeframe.H1))
        if mine and other:
            v = return_correlation(mine.candles.close[-200:], other.candles.close[-200:])
            if v is not None:
                corr[(p.symbol, asset["symbol"])] = round(v, 2)
    check = check_limits(rs, asset["symbol"], Direction(body.direction), ps.risk_amount, opens,
                         n_today, pnl_today, corr)
    warnings = ps.warnings + check.warnings
    if not asset["spec_verified"]:
        warnings.append("مواصفات العقد غير مؤكدة من الوسيط — راجع حجم العقد وقيمة النقطة")
    return {**ps.to_dict(), "lots": ps.lots, "allowed": check.allowed and ps.lots > 0,
            "warnings": warnings, "account_currency": rs.account_currency,
            "risk_percent": round(ps.risk_amount / rs.capital * 100, 3), "correlations":
                {f"{a}/{b}": v for (a, b), v in corr.items()}, "conversion_prices": mids}


class JournalIn(BaseModel):
    signal_id: Optional[int] = None
    symbol: str
    direction: Literal["BUY", "SELL"]
    lots: float = Field(gt=0)
    entry: float
    stop_loss: float
    risk_amount: float = Field(gt=0)
    note: Optional[str] = None


@router.get("/journal", dependencies=[Depends(auth)])
def journal(open_only: bool = False, st=Depends(state)):
    return repo.list_journal(st.db, open_only)


@router.post("/journal", dependencies=[Depends(auth)])
def add_journal(body: JournalIn, st=Depends(state)):
    d = body.model_dump()
    d["symbol"] = d["symbol"].upper()
    d["opened_at"] = now().isoformat()
    return {"id": repo.add_journal(st.db, d)}


class JournalClose(BaseModel):
    pnl: float


@router.post("/journal/{jid}/close", dependencies=[Depends(auth)])
def close_journal(jid: int, body: JournalClose, st=Depends(state)):
    if not repo.close_journal(st.db, jid, body.pnl, now()):
        raise HTTPException(404, "not found or already closed")
    return {"closed": jid}


# ------------------------------------------------------------------ reports
@router.get("/reports/latest", dependencies=[Depends(auth)])
def latest_report(st=Depends(state)):
    r = repo.latest_report(st.db)
    if not r:
        raise HTTPException(404, "no report yet")
    return {k: r[k] for k in ("id", "created_at", "kind", "generator", "content", "data_as_of")} | \
        {"sources": r["data"].get("sources", [])}


@router.post("/reports/generate", dependencies=[Depends(require_admin)])
async def generate_report(refresh: bool = True, st=Depends(state)):
    if refresh:
        await st.run_scan()
    async with st.lock:
        return await reports.generate(st.db, now(), kind="manual")


# ------------------------------------------------------------------ macro & AI analyst
@router.get("/macro", dependencies=[Depends(auth)])
def macro(st=Depends(state)):
    from ..engine.sessions import kill_zone, next_session_change, session_name
    t = now()
    snap = st.macro.snapshot(t)
    snap["session"] = {"name": session_name(t), "kill_zone": kill_zone(t), "next_change": next_session_change(t).isoformat()}
    gold = repo.get_analysis(st.db, "XAUUSD")
    snap["dollar"] = gold["payload"].get("dollar") if gold else None
    from ..services import llm
    snap["configured"] = {"alphavantage": bool(st.settings.alphavantage_api_key), "fmp": bool(st.settings.fmp_api_key),
                          "claude": llm.configured(), "ai_model": llm.describe()}
    return snap


@router.get("/ai/brief", dependencies=[Depends(auth)])
def ai_brief(symbol: str = "XAUUSD", st=Depends(state)):
    from ..services import ai_analyst
    b = ai_analyst.latest_brief(st.db, symbol)
    if not b:
        from ..services import llm
        raise HTTPException(404, "no AI brief yet" if llm.configured() else "AI_NOT_CONFIGURED")
    return b


@router.post("/ai/brief/refresh", dependencies=[Depends(require_admin)])
async def ai_brief_refresh(symbol: str = "XAUUSD", st=Depends(state)):
    from ..services import ai_analyst
    from ..services import llm
    if not llm.configured():
        raise HTTPException(400, "AI_NOT_CONFIGURED")
    async with st.lock:
        await st.macro.refresh()
        await st.refresh_briefs(force=True, symbols=[symbol.upper()])
    b = ai_analyst.latest_brief(st.db, symbol)
    if not b:
        raise HTTPException(503, "AI brief failed — check the server log")
    return b


# ------------------------------------------------------------------ scan & notifications
@router.post("/scan", dependencies=[Depends(require_admin)])
async def scan_now(symbol: Optional[str] = None, st=Depends(state)):
    return await st.run_scan([symbol.upper()] if symbol else None)


@router.get("/notifications", dependencies=[Depends(auth)])
def notifications(after_id: int = 0, limit: int = 100, st=Depends(state)):
    return repo.notifications_after(st.db, after_id, limit)


class DeviceIn(BaseModel):
    token: str
    platform: str = "android"


@router.post("/devices", dependencies=[Depends(auth)])
def register_device(body: DeviceIn, st=Depends(state)):
    repo.add_device(st.db, body.token, body.platform)
    return {"ok": True}


@router.get("/strategy-providers/haitham_iron_stops/current", dependencies=[Depends(auth)])
def iron_stops_channel_current(st=Depends(state)):
    from ..services.iron_stops_channel import current
    return current(st.db) or {"provider_id":"haitham_iron_stops","symbol":"XAUUSD",
        "strategy_timeframe":"M15_M30","state":"data_unavailable","signal":None,
        "scheduled_at":None,"window_ends_at":None,"next_scheduled_at":None}


@router.get("/strategy-providers/haitham_iron_stops/history", dependencies=[Depends(auth)])
def iron_stops_channel_history(st=Depends(state)):
    from ..services.iron_stops_channel import history
    return history(st.db)


@router.get("/strategy-providers/haitham_iron_stops/receiver/status", dependencies=[Depends(require_admin)])
def iron_stops_receiver_status(st=Depends(state)):
    """Read-only receiver state and the quarantine/conflict review list."""
    from ..services.iron_receiver import receiver_status
    return receiver_status(st.db)
