"""Follows every open signal candle-by-candle and records the honest outcome."""
from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import datetime, timezone

from ..db import repo
from ..db.database import Database, iso, parse_iso
from ..engine.models import Direction, SignalStatus, Timeframe
from ..engine.risk import ConversionError, position_size
from ..engine.tracker import Costs, ManagementPlan, TrackEvent, TrackState, step
from .market_data import DataUnavailable, MarketDataService

log = logging.getLogger(__name__)

TEXT = {
    "ENTRY_ZONE": ("وصول السعر لمنطقة الدخول", "notif_entry"),
    "FILLED": ("تم تفعيل الصفقة (دخول)", "filled"),
    "NEAR_STOP": ("السعر يقترب من وقف الخسارة", "near_stop"),
    "TP1": ("تحقق الهدف الأول TP1", "targets"),
    "TP2": ("تحقق الهدف الثاني TP2", "targets"),
    "TP3": ("تحقق الهدف الثالث TP3", "targets"),
    "STOP": ("ضرب وقف الخسارة", "targets"),
    "BREAKEVEN": ("خروج على نقطة الدخول بعد TP1", "targets"),
    "CANCELLED": ("إلغاء التوصية", "cancelled"),
    "EXPIRED": ("انتهت صلاحية التوصية دون دخول", "cancelled"),
}


def state_to_json(s: TrackState) -> dict:
    d = asdict(s)
    d["direction"] = s.direction.value
    d["status"] = s.status.value
    d["events"] = [asdict(e) for e in s.events]
    return d


def state_from_json(d: dict) -> TrackState:
    d = dict(d)
    d["direction"] = Direction(d["direction"])
    d["status"] = SignalStatus(d["status"])
    d["events"] = [TrackEvent(**e) for e in d.get("events", [])]
    d.pop("last_ts", None)
    return TrackState(**d)


def tracking_tf(asset: dict) -> Timeframe:
    tfs = [Timeframe(t) for t in asset["timeframes"]]
    return min(tfs, key=lambda t: t.minutes)


async def track_all(db: Database, md: MarketDataService, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    settings = repo.get_settings(db)
    mg = settings["management"]
    plan = ManagementPlan(tuple(mg["partials"]), mg["breakeven_after_tp1"])
    risk_amount = settings["risk"]["risk_per_trade"]
    changed = 0
    for sig in repo.open_signals(db):
        iron = sig.get("payload", {}).get("strategy") == "haitham_iron_stops"
        signal_plan = ManagementPlan((1.0,), False) if iron else plan
        asset = repo.get_asset(db, sig["symbol"])
        if asset is None:
            continue
        tf = tracking_tf(asset)
        try:
            series = await md.series(asset, tf)
        except DataUnavailable as e:
            log.info("tracking skipped %s: %s", sig["symbol"], e)
            continue
        raw = sig.get("track_state")
        if raw:
            last_ts = raw.get("last_ts", 0)
            st = state_from_json(raw)
        else:
            payload = sig["payload"]
            st = TrackState(Direction(sig["direction"]), sig["entry"], sig["stop_loss"],
                            [t for t in (sig["tp1"], sig["tp2"], sig["tp3"]) if t is not None],
                            int(parse_iso(sig["expires_at"]).timestamp()),
                            invalidation=payload["zone"][0] if sig["direction"] == "BUY" else payload["zone"][1],
                            status=SignalStatus(sig["status"]))
            if iron:
                st.current_stop = st.stop
                st.filled_at = int(parse_iso(sig["issued_at"]).timestamp())
            last_ts = int(parse_iso(sig["issued_at"]).timestamp())
        costs = _costs(db, asset, st, risk_amount, md)
        c = series.candles
        new_events: list[TrackEvent] = []
        times = c.time.astype("int64")
        for i in range(len(c)):
            t = int(times[i])
            if t < last_ts:      # candle opened before the signal was issued / already processed
                continue
            new_events += step(st, t, float(c.open[i]), float(c.high[i]), float(c.low[i]),
                               float(c.close[i]), signal_plan, costs)
            last_ts = t + 1
            if st.done:
                break
        # expiry can happen without new candles (e.g. data gap)
        if not st.done and st.status is not SignalStatus.ACTIVE and now.timestamp() >= st.expires_at:
            st.status = SignalStatus.EXPIRED
            ev = TrackEvent("EXPIRED", int(now.timestamp()), float(c.close[-1]))
            st.events.append(ev)
            new_events.append(ev)
        state = state_to_json(st)
        state["last_ts"] = last_ts
        # before a fill, the scanner owns PENDING/CONFIRMED; the tracker owns everything after
        status = st.status.value if st.status in (SignalStatus.ACTIVE, SignalStatus.CLOSED,
                                                  SignalStatus.CANCELLED, SignalStatus.EXPIRED) else sig["status"]
        closed = st.status is SignalStatus.CLOSED
        repo.save_track(
            db, sig["id"], status, state,
            filled_at=iso(datetime.fromtimestamp(st.filled_at, timezone.utc)) if st.filled_at else None,
            closed_at=iso(now) if st.done else None,
            result_r=round(st.realized_r, 4) if closed else None,
            result_money=round(st.realized_r * risk_amount, 2) if closed else None,
            tps_hit=sum(st.hits))
        for ev in new_events:
            changed += 1
            _notify(db, sig, ev, settings)
    return changed


def _costs(db: Database, asset: dict, st: TrackState, risk_amount: float, md: MarketDataService) -> Costs:
    commission_r = 0.0
    if asset["commission_per_lot"] > 0:
        try:
            spec = repo.spec_of(asset)
            mids = {k: v for k, v in ((p, md.cached_close(p)) for p in ("USDJPY", "USDCAD", "GBPUSD", "EURUSD"))
                    if v}
            ps = position_size(spec, st.entry, st.stop, risk_amount, "USD", mids)
            commission_r = asset["commission_per_lot"] * ps.lots / risk_amount if ps.lots else 0.0
        except (ConversionError, ValueError):
            pass
    spread = max(asset["typical_spread"], md.spreads.get(asset["symbol"], 0.0))
    return Costs(spread=spread, slippage=0.0, commission_r=commission_r)


def _notify(db: Database, sig: dict, ev: TrackEvent, settings: dict) -> None:
    at = datetime.fromtimestamp(ev.time, timezone.utc)
    repo.add_signal_event(db, sig["id"], ev.kind, ev.price, at)
    title, pref = TEXT.get(ev.kind, (ev.kind, None))
    prefs = settings["notifications"]
    if pref == "notif_entry":
        pref = "entry_zone"
    if pref and not prefs.get(pref, True):
        return
    d = "شراء" if sig["direction"] == "BUY" else "بيع"
    repo.add_notification(db, f"signal:{sig['id']}:{ev.kind}", ev.kind,
                          f"{title} — {sig['symbol']}",
                          f"{d} {sig['symbol']} {sig['timeframe']} | السعر {ev.price:g}", sig["id"])
