"""Periodic market scan: fetch -> analyse -> store opportunities -> queue notifications."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ..db import repo
from ..db.database import Database
from ..engine.detector import DetectorConfig, MarketContext, analyze_asset
from ..engine.models import SignalStatus, Timeframe
from . import ai_analyst, signal_chart
from .market_data import MarketDataService

log = logging.getLogger(__name__)
ACTIONABLE = (SignalStatus.CONFIRMED, SignalStatus.PENDING)


@dataclass
class ScanSummary:
    started_at: datetime
    assets: int = 0
    analysed: int = 0
    new_signals: int = 0
    skipped: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"started_at": self.started_at.isoformat(), "assets": self.assets, "analysed": self.analysed,
                "new_signals": self.new_signals, "skipped": self.skipped}


def _cfg(settings: dict) -> DetectorConfig:
    sc, nw, st = settings["scan"], settings["news"], settings["strategy"]
    tt_params = st.get("trend_targets", {})
    return DetectorConfig(min_rr_tp2=sc["min_rr_tp2"], min_score_actionable=sc["min_score_actionable"],
                          expiry_bars=sc["expiry_bars"], news_before_min=nw["blackout_before_min"],
                          news_after_min=nw["blackout_after_min"],
                          strategies=tuple(st["enabled"]),
                          trend_length=tt_params.get("trend_length", 10),
                          set_targets=tt_params.get("set_targets", 0))


def _tfs(values: list[str]) -> list[Timeframe]:
    order = Timeframe.ordered()
    return sorted({Timeframe(v) for v in values}, key=order.index)


async def scan(db: Database, md: MarketDataService, now: datetime, symbols: list[str] | None = None,
               context: MarketContext | None = None) -> ScanSummary:
    settings = repo.get_settings(db)
    cfg = _cfg(settings)
    ai_cfg = settings["ai"]
    use_ai = ai_analyst.enabled(ai_cfg) and ai_cfg.get("review_signals", True)
    macro_view = (context.macro if context else None) or {}
    events = repo.events_between(db, now - timedelta(hours=2), now + timedelta(days=2))
    summary = ScanSummary(now)
    # Separate strategy lifecycle: never gated by the first method or its score.
    from . import iron_stops
    try:
        summary.new_signals += await iron_stops.scan(db, md, now)
    except Exception:
        log.exception("Iron Stops scan failed; first strategy continues")
    assets = [a for a in repo.list_assets(db, enabled_only=True) if not symbols or a["symbol"] in symbols]
    summary.assets = len(assets)
    for asset in assets:
        tfs = _tfs(asset["timeframes"])
        setup = [t for t in _tfs(asset["setup_timeframes"]) if t in tfs]
        data, meta = await md.multi(asset, tfs)
        if not data:
            summary.skipped.append(f"{asset['symbol']}: {'; '.join(meta['errors'][:1])}")
            continue
        source = ", ".join(meta["sources"])
        result = analyze_asset(asset["symbol"], data, setup, events, now, cfg, data_source=source, context=context)
        payload = result.to_dict()
        payload["data_meta"] = {"stale_timeframes": meta["stale"], "errors": meta["errors"], "sources": meta["sources"]}
        # A separate indicator-state view. It never feeds _store or notification rules.
        if asset["symbol"] == "XAUUSD":
            previous = repo.get_analysis(db, asset["symbol"])
            current = dict((previous or {}).get("payload", {}).get("current_setups", {}))
            for tf in (Timeframe.M15, Timeframe.H1, Timeframe.H4):
                if tf not in data:
                    continue
                setup_view = signal_chart.current_setup(data[tf], cfg, now, source,
                    current.get(tf.value), stale=tf.value in meta["stale"])
                if setup_view:
                    setup_view["chart"]["timeframe"] = tf.value
                    current[tf.value] = setup_view
            payload["current_setups"] = current
        repo.save_analysis(db, asset["symbol"], payload, result.as_of)
        summary.analysed += 1
        stale_setup = [t for t in setup if t.value in meta["stale"]]
        for opp in result.opportunities:
            if stale_setup:
                # never issue a trade from outdated prices
                opp.status = SignalStatus.WATCH
                opp.warnings.append("بيانات قديمة: " + ", ".join(t.value for t in stale_setup))
            if not asset["spec_verified"]:
                opp.warnings.append("مواصفات العقد غير مؤكدة — راجعها قبل حساب اللوت")
            await _apply_ai(db, opp, payload, macro_view, settings, use_ai)
            _store(db, opp, settings, summary, candles=data.get(opp.timeframe), cfg=cfg,
                   stale=opp.timeframe.value in meta["stale"])
    return summary


async def _apply_ai(db: Database, opp, analysis: dict, macro: dict, settings: dict, use_ai: bool) -> None:
    """Attach the (cached) AI verdict. New paid reviews only for actionable, non-stale ideas."""
    review = ai_analyst.get_review(db, opp.setup_key)
    actionable = opp.status in ACTIONABLE and opp.score.total >= settings["scan"]["min_score_actionable"]
    if review is None and use_ai and actionable:
        review = await ai_analyst.review_signal(db, opp.to_dict(), analysis, macro)
    if not review:
        return
    opp.ai_review = review
    opp.score.ai_adjustment = review["adjustment"]
    label = {"CONFIRM": "أكّد", "DOWNGRADE": "خفّض تقييم", "REJECT": "رفض"}[review["verdict"]]
    opp.score.notes.append(f"المحلل الذكي {label} الفكرة ({review['adjustment']:+.0f})")
    if review["verdict"] == "REJECT":
        opp.status = SignalStatus.WATCH
        opp.warnings.append("المحلل الذكي رفض الفكرة: " + review.get("summary", "")[:160])
    elif opp.status in ACTIONABLE and opp.score.total < settings["scan"]["min_score_actionable"]:
        opp.status = SignalStatus.WATCH


def _store(db: Database, opp, settings: dict, summary: ScanSummary, *, candles=None, cfg=None, stale=False) -> None:
    existing = repo.get_signal_by_key(db, opp.setup_key)
    if existing is None:
        if opp.status is SignalStatus.WATCH and opp.score.total < settings["scan"]["min_score_actionable"] - 10:
            return  # don't flood history with weak watch-only ideas
        chart = signal_chart.snapshot(opp, candles, cfg, stale=stale) if cfg is not None else None
        sid = repo.insert_signal(db, opp, chart)
        if sid is None:
            return
        if opp.status in ACTIONABLE:
            summary.new_signals += 1
    else:
        sid = existing["id"]
        if existing["status"] in ("PENDING", "WATCH", "CONFIRMED"):
            repo.refresh_signal_status(db, opp.setup_key, opp.status.value, opp.score.total,
                                       opp.grade.value, opp.to_dict())
    if opp.status in ACTIONABLE and opp.score.total >= settings["scan"]["min_score_notify"] \
            and settings["notifications"]["new_signal"]:
        d = "شراء" if opp.direction.value == "BUY" else "بيع"
        tag = "مؤكدة" if opp.status is SignalStatus.CONFIRMED else "تنتظر التأكيد"
        repo.add_notification(
            db, f"signal:{sid}:new", "NEW_SIGNAL",
            f"فرصة {d} {opp.symbol} ({opp.grade.value}) — {tag}",
            f"دخول {opp.entry:g} | وقف {opp.stop_loss:g} | TP1 {opp.take_profits[0]:g} | "
            f"تقييم {opp.score.total:.0f}/100 | {opp.timeframe.value}"
            + (f" | الذكاء الاصطناعي: {opp.ai_review['verdict']}" if opp.ai_review else ""), sid)
        if opp.status is SignalStatus.CONFIRMED and settings["notifications"]["entry_zone"]:
            repo.add_notification(db, f"signal:{sid}:CONFIRMED", "CONFIRMED",
                                  f"تحقق شرط التأكيد {opp.symbol}",
                                  f"{d} — " + (opp.reasons[-1] if opp.reasons else ""), sid)
