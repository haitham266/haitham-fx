"""Repository functions — the only place SQL lives."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from ..engine.models import InstrumentSpec, Opportunity, SignalStatus
from ..engine.news import EconomicEvent
from ..engine.risk import RiskSettings
from ..providers.symbols import DEFAULT_ASSETS, DEFAULT_SETUP_TFS, DEFAULT_TFS
from .database import Database, iso, parse_iso, row_to_dict, utcnow

ASSET_JSON = ("timeframes", "setup_timeframes", "provider_symbols")

DEFAULT_SETTINGS: dict[str, Any] = {
    "risk": {"capital": 50_000, "risk_per_trade": 70, "max_trades_per_day": 6,
             "max_daily_loss": 350, "max_open_trades": 3, "account_currency": "USD",
             "correlation_threshold": 0.7},
    "news": {"blackout_before_min": 30, "blackout_after_min": 30},
    "scan": {"interval_min": 15, "min_score_notify": 70, "min_score_actionable": 60,
             "min_rr_tp2": 1.5, "expiry_bars": 24},
    "report": {"daily_time_utc": "05:00", "language": "ar", "use_ai": True},
    "notifications": {"new_signal": True, "entry_zone": True, "filled": True, "near_stop": True,
                      "targets": True, "cancelled": True, "news": True, "news_lead_min": 15},
    "chart": {"source": "tv_oanda", "theme": "dark"},
    "ai": {"enabled": True, "review_signals": True, "brief_symbols": ["XAUUSD"], "brief_interval_min": 60},
    "management": {"partials": [0.5, 0.3, 0.2], "breakeven_after_tp1": True},
    # pluggable named strategies ("methods"). enabled: which engines issue signals.
    # display_names: user-facing method names (set by the user; neutral defaults).
    "strategy": {"enabled": ["trend_targets"],
                 "display_names": {"trend_targets": "Haitham Target Trend",
                                   "smc_zones": "تحليل المناطق"},
                 "trend_targets": {"trend_length": 10, "set_targets": 0}},
}


# ---------------------------------------------------------------- settings
def get_settings(db: Database) -> dict[str, Any]:
    out = json.loads(json.dumps(DEFAULT_SETTINGS))
    for r in db.q("SELECT key, value FROM settings"):
        if r["key"].startswith("_runtime_"):
            continue
        val = json.loads(r["value"])
        if isinstance(val, dict) and isinstance(out.get(r["key"]), dict):
            out[r["key"]].update(val)
        else:
            out[r["key"]] = val
    return out


def update_settings(db: Database, patch: dict[str, Any]) -> dict[str, Any]:
    current = get_settings(db)
    for k, v in patch.items():
        if k not in DEFAULT_SETTINGS:
            raise KeyError(f"unknown settings section: {k}")
        if isinstance(v, dict):
            unknown = set(v) - set(DEFAULT_SETTINGS[k])
            if unknown:
                raise KeyError(f"unknown keys in {k}: {sorted(unknown)}")
            current[k].update(v)
        db.run("INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (k, json.dumps(current[k])))
    return current


def risk_settings(db: Database) -> RiskSettings:
    r = get_settings(db)["risk"]
    return RiskSettings(**r)


# ---------------------------------------------------------------- users & auth tokens

class DuplicateEmail(Exception):
    """An account with this (lowercased) email already exists."""


def create_user(db: Database, email: str, password_hash: str, role: str = "user") -> dict[str, Any]:
    uid = db.insert_id("INSERT INTO users(email, password_hash, role, created_at) VALUES (?,?,?,?) "
                       "ON CONFLICT(email) DO NOTHING", (email, password_hash, role, iso(utcnow())))
    if uid is None:
        raise DuplicateEmail(email)
    return get_user_by_id(db, uid)


def get_user_by_email(db: Database, email: str) -> dict[str, Any] | None:
    return row_to_dict(db.one("SELECT * FROM users WHERE email=?", (email,)))


def get_user_by_id(db: Database, user_id: int) -> dict[str, Any] | None:
    return row_to_dict(db.one("SELECT * FROM users WHERE id=?", (user_id,)))


def set_user_role(db: Database, user_id: int, role: str) -> dict[str, Any]:
    """Change a user's role (used by the offline admin CLI, never by the API)."""
    db.run("UPDATE users SET role=? WHERE id=?", (role, user_id))
    return get_user_by_id(db, user_id)


ADMIN_BOOTSTRAP_MARKER = "admin_bootstrap_consumed"


def consume_admin_bootstrap(db: Database, user_id: int) -> str:
    """One-time launch bootstrap, atomic. Inside one transaction: claim the durable marker and
    promote ``user_id``. Returns "promoted" / "already_admin" (marker consumed either way) or
    "used" when the marker already exists (nothing changes). The marker lives in the database,
    so it survives restarts and a still-set env token cannot be replayed."""
    with db.tx() as t:
        row = t.execute("INSERT INTO system_markers(name, value, created_at) VALUES (?,?,?) "
                        "ON CONFLICT(name) DO NOTHING RETURNING name",
                        (ADMIN_BOOTSTRAP_MARKER, json.dumps({"user_id": user_id}), iso(utcnow()))).fetchone()
        if row is None:
            return "used"
        u = t.execute("SELECT role FROM users WHERE id=?" + db.for_update, (user_id,)).fetchone()
        if u is None:
            raise LookupError("user not found")  # rolls the marker back too
        if u["role"] == "admin":
            return "already_admin"
        t.execute("UPDATE users SET role='admin' WHERE id=?", (user_id,))
        return "promoted"


def insert_token(db: Database, token_hash: str, user_id: int, expires_at) -> None:
    db.run("INSERT INTO auth_tokens(token_hash, user_id, created_at, expires_at) VALUES (?,?,?,?)",
           (token_hash, user_id, iso(utcnow()), iso(expires_at)))


def user_for_token(db: Database, token_hash: str, now) -> dict[str, Any] | None:
    """The token's user when the token exists and has not expired."""
    row = db.one("SELECT u.* FROM auth_tokens t JOIN users u ON u.id=t.user_id "
                 "WHERE t.token_hash=? AND t.expires_at > ?", (token_hash, iso(now)))
    return row_to_dict(row)


def delete_token(db: Database, token_hash: str) -> None:
    db.run("DELETE FROM auth_tokens WHERE token_hash=?", (token_hash,))


# ---------------------------------------------------------------- app release metadata
RELEASE_ZERO = {"version_code": 0, "version_name": "", "apk_url": "", "sha256": "",
                "min_supported_code": 0}


def get_release(db: Database) -> dict[str, Any]:
    row = db.one("SELECT * FROM app_release WHERE id=1")
    return row_to_dict(row) if row else dict(RELEASE_ZERO)


def set_release(db: Database, rel: dict[str, Any]) -> dict[str, Any]:
    db.run("INSERT INTO app_release(id, version_code, version_name, apk_url, sha256,"
           " min_supported_code, updated_at) VALUES (1,?,?,?,?,?,?) "
           "ON CONFLICT(id) DO UPDATE SET version_code=excluded.version_code,"
           " version_name=excluded.version_name, apk_url=excluded.apk_url, sha256=excluded.sha256,"
           " min_supported_code=excluded.min_supported_code, updated_at=excluded.updated_at",
           (rel["version_code"], rel["version_name"], rel["apk_url"], rel["sha256"],
            rel["min_supported_code"], iso(utcnow())))
    return get_release(db)


# ---------------------------------------------------------------- assets
def seed_assets(db: Database) -> None:
    if db.one("SELECT 1 FROM assets LIMIT 1"):
        return
    for a in DEFAULT_ASSETS:
        upsert_asset(db, a)


def upsert_asset(db: Database, a: dict[str, Any]) -> dict[str, Any]:
    sym = a["symbol"].upper().replace("/", "")
    existing = get_asset(db, sym) or {}
    merged = {
        "symbol": sym, "display_name": sym, "asset_class": "fx", "enabled": 1, "favorite": 0,
        "priority": 0, "timeframes": DEFAULT_TFS, "setup_timeframes": DEFAULT_SETUP_TFS,
        "provider_symbols": {}, "min_lot": 0.01, "lot_step": 0.01, "max_lot": 100,
        "commission_per_lot": 0.0, "typical_spread": 0.0, "spec_verified": 0,
        "created_at": iso(utcnow()),
        **existing, **{k: v for k, v in a.items() if v is not None or k == "provider_symbols"},
    }
    merged["symbol"] = sym
    for req in ("contract_size", "tick_size", "pip_size", "quote_currency"):
        if merged.get(req) in (None, ""):
            raise ValueError(f"{req} is required for {sym}")
    cols = ["symbol", "display_name", "asset_class", "enabled", "favorite", "priority", "timeframes",
            "setup_timeframes", "provider_symbols", "contract_size", "tick_size", "pip_size",
            "quote_currency", "min_lot", "lot_step", "max_lot", "commission_per_lot",
            "typical_spread", "spec_verified", "created_at"]
    vals = [json.dumps(merged[c]) if c in ASSET_JSON else
            (int(merged[c]) if c in ("enabled", "favorite", "spec_verified") else merged[c]) for c in cols]
    db.run(f"INSERT INTO assets({','.join(cols)}) VALUES ({','.join('?' * len(cols))}) "
           f"ON CONFLICT(symbol) DO UPDATE SET " + ",".join(f"{c}=excluded.{c}" for c in cols[1:]
                                                            if c != "created_at"), vals)
    return get_asset(db, sym)


def get_asset(db: Database, symbol: str) -> dict[str, Any] | None:
    return row_to_dict(db.one("SELECT * FROM assets WHERE symbol=?", (symbol.upper(),)), ASSET_JSON)


def list_assets(db: Database, enabled_only: bool = False) -> list[dict[str, Any]]:
    sql = "SELECT * FROM assets" + (" WHERE enabled=1" if enabled_only else "") + \
          " ORDER BY favorite DESC, priority DESC, symbol"
    return [row_to_dict(r, ASSET_JSON) for r in db.q(sql)]


def delete_asset(db: Database, symbol: str) -> bool:
    return db.run("DELETE FROM assets WHERE symbol=?", (symbol.upper(),)).rowcount > 0


def spec_of(asset: dict[str, Any]) -> InstrumentSpec:
    return InstrumentSpec(asset["symbol"], asset["contract_size"], asset["tick_size"], asset["pip_size"],
                          asset["quote_currency"], asset["min_lot"], asset["lot_step"], asset["max_lot"],
                          asset["commission_per_lot"], asset["asset_class"])


# ---------------------------------------------------------------- signals
SIGNAL_JSON = ("payload", "track_state")
OPEN_STATUSES = (SignalStatus.CONFIRMED.value, SignalStatus.PENDING.value, SignalStatus.ACTIVE.value)


def insert_signal(db: Database, o: Opportunity, chart_snapshot: dict | None = None) -> int | None:
    """Insert a new opportunity; returns id, or None if this setup was already issued."""
    tps = o.take_profits + [None, None]
    payload = o.to_dict()
    if chart_snapshot is not None:
        payload["chart_snapshot"] = chart_snapshot
    return db.insert_id(
        """INSERT INTO signals(setup_key, symbol, direction, timeframe, status, grade, score,
           market_price, entry, stop_loss, tp1, tp2, tp3, payload, issued_at, expires_at, updated_at,
           data_source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(setup_key) DO NOTHING""",
        (o.setup_key, o.symbol, o.direction.value, o.timeframe.value, o.status.value, o.grade.value,
         o.score.total, o.market_price, o.entry, o.stop_loss, tps[0], tps[1], tps[2],
         json.dumps(payload, ensure_ascii=False, allow_nan=False), iso(o.issued_at), iso(o.expires_at),
         iso(o.issued_at), o.data_source))


def refresh_signal_status(db: Database, setup_key: str, status: str, score: float, grade: str,
                          payload: dict) -> None:
    """Re-scan of an already issued setup: update its status while it hasn't been filled.
    Entry/SL/TP are frozen at issue time so the history can't be rewritten."""
    with db.tx() as t:  # portable read / merge / write (no engine-specific JSON functions)
        row = t.execute("SELECT payload FROM signals WHERE setup_key=? AND status IN ('PENDING','WATCH','CONFIRMED')"
                        + db.for_update, (setup_key,)).fetchone()
        if row is None:
            return
        doc = json.loads(row["payload"])
        doc.update({"status": status, "score": payload["score"], "reasons": payload["reasons"],
                    "warnings": payload.get("warnings", []), "ai_review": payload.get("ai_review"),
                    "grade": grade, "targets_hit": payload.get("targets_hit", [])})
        t.execute("UPDATE signals SET status=?, score=?, grade=?, updated_at=?, payload=? WHERE setup_key=?",
                  (status, score, grade, iso(utcnow()), json.dumps(doc, ensure_ascii=False), setup_key))


def get_signal(db: Database, signal_id: int) -> dict[str, Any] | None:
    return row_to_dict(db.one("SELECT * FROM signals WHERE id=?", (signal_id,)), SIGNAL_JSON)


def get_signal_by_key(db: Database, key: str) -> dict[str, Any] | None:
    return row_to_dict(db.one("SELECT * FROM signals WHERE setup_key=?", (key,)), SIGNAL_JSON)


def list_signals(db: Database, *, symbol: str | None = None, direction: str | None = None,
                 statuses: list[str] | None = None, grades: list[str] | None = None,
                 timeframe: str | None = None, since: datetime | None = None,
                 limit: int = 200, order: str = "score") -> list[dict[str, Any]]:
    where, params = [], []
    if symbol:
        where.append("symbol=?"); params.append(symbol.upper())
    if direction:
        where.append("direction=?"); params.append(direction.upper())
    if statuses:
        where.append(f"status IN ({','.join('?' * len(statuses))})"); params += statuses
    if grades:
        where.append(f"grade IN ({','.join('?' * len(grades))})"); params += grades
    if timeframe:
        where.append("timeframe=?"); params.append(timeframe)
    if since:
        where.append("issued_at>=?"); params.append(iso(since))
    sql = "SELECT * FROM signals" + (" WHERE " + " AND ".join(where) if where else "")
    sql += " ORDER BY score DESC, issued_at DESC" if order == "score" else " ORDER BY issued_at DESC"
    sql += " LIMIT ?"
    params.append(limit)
    return [row_to_dict(r, SIGNAL_JSON) for r in db.q(sql, tuple(params))]


def open_signals(db: Database) -> list[dict[str, Any]]:
    return list_signals(db, statuses=list(OPEN_STATUSES), limit=1000, order="time")


def save_track(db: Database, signal_id: int, status: str, state: dict, *, filled_at=None,
               closed_at=None, result_r=None, result_money=None, tps_hit=0) -> None:
    db.run("""UPDATE signals SET status=?, track_state=?, updated_at=?,
              filled_at=COALESCE(filled_at, ?), closed_at=COALESCE(closed_at, ?),
              result_r=COALESCE(?, result_r), result_money=COALESCE(?, result_money), tps_hit=?
              WHERE id=?""",
           (status, json.dumps(state), iso(utcnow()), filled_at, closed_at, result_r, result_money,
            tps_hit, signal_id))


def add_signal_event(db: Database, signal_id: int, kind: str, price: float | None, at: datetime) -> bool:
    cur = db.run("INSERT INTO signal_events(signal_id, kind, price, at) VALUES (?,?,?,?) "
                 "ON CONFLICT(signal_id, kind) DO NOTHING", (signal_id, kind, price, iso(at)))
    return cur.rowcount > 0


def signal_events(db: Database, signal_id: int) -> list[dict]:
    return [dict(r) for r in db.q("SELECT kind, price, at FROM signal_events WHERE signal_id=? ORDER BY id",
                                  (signal_id,))]


def closed_results(db: Database, *, symbol: str | None = None, since: datetime | None = None,
                   asset_class: str | None = None) -> list[dict]:
    sql = """SELECT s.symbol, s.direction, s.grade, s.result_r, s.result_money, s.closed_at, s.tps_hit
             FROM signals s LEFT JOIN assets a ON a.symbol = s.symbol
             WHERE s.status='CLOSED' AND s.filled_at IS NOT NULL"""
    params: list = []
    if symbol:
        sql += " AND s.symbol=?"; params.append(symbol.upper())
    if since:
        sql += " AND s.closed_at>=?"; params.append(iso(since))
    if asset_class:
        sql += " AND a.asset_class=?"; params.append(asset_class)
    return [dict(r) for r in db.q(sql + " ORDER BY s.closed_at", tuple(params))]


# ---------------------------------------------------------------- notifications
def add_notification(db: Database, dedupe_key: str, kind: str, title: str, body: str,
                     signal_id: int | None = None, *, provider_id: str | None = None,
                     source_trade_key: str | None = None, event_type: str | None = None) -> int | None:
    """Queue one notification. provider_id/source_trade_key/event_type are the additive
    provider-attribution envelope (null on rows written before it existed)."""
    return db.insert_id("""INSERT INTO notifications(dedupe_key, kind, title, body, signal_id, created_at,
                                                      provider_id, source_trade_key, event_type)
                           VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(dedupe_key) DO NOTHING""",
                        (dedupe_key, kind, title, body, signal_id, iso(utcnow()),
                         provider_id, source_trade_key, event_type))


# ---------------------------------------------------------------- runtime key/value (internal state, never user settings)
def get_runtime(db: Database, key: str) -> dict | None:
    row = db.one("SELECT value FROM settings WHERE key=?", (key,))
    return json.loads(row["value"]) if row else None


def set_runtime(db: Database, key: str, value: dict) -> None:
    db.run("INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
           (key, json.dumps(value, ensure_ascii=False)))


# ---------------------------------------------------------------- iron channel receiver events
def quarantined_channel_events(db: Database, limit: int = 50) -> list[dict]:
    """Events needing owner review: unparsable posts and edit conflicts (not daily reports)."""
    return [dict(r) for r in db.q(
        "SELECT id, update_id, message_id, kind, telegram_at, parse_status, event_type,"
        " source_trade_key, quarantine_reason, received_at FROM iron_channel_events"
        " WHERE parse_status IN ('quarantined','conflict') ORDER BY id DESC LIMIT ?", (limit,))]


def channel_events(db: Database, limit: int = 100) -> list[dict]:
    return [dict(r) for r in db.q(
        "SELECT * FROM iron_channel_events ORDER BY id DESC LIMIT ?", (limit,))]


def notifications_after(db: Database, after_id: int, limit: int = 100) -> list[dict]:
    return [dict(r) for r in db.q("SELECT * FROM notifications WHERE id>? ORDER BY id LIMIT ?",
                                  (after_id, limit))]


def mark_pushed(db: Database, ids: list[int]) -> None:
    if ids:
        db.run(f"UPDATE notifications SET pushed=1 WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))


def unpushed(db: Database) -> list[dict]:
    return [dict(r) for r in db.q("SELECT * FROM notifications WHERE pushed=0 ORDER BY id")]


# ---------------------------------------------------------------- economic calendar
def upsert_events(db: Database, events: list[EconomicEvent]) -> int:
    n = 0
    with db.tx() as c:
        for e in events:
            c.execute("""INSERT INTO economic_events(event_time, currency, title, impact, actual, forecast,
                         previous, source) VALUES (?,?,?,?,?,?,?,?)
                         ON CONFLICT(event_time, currency, title) DO UPDATE SET impact=excluded.impact,
                         actual=excluded.actual, forecast=excluded.forecast, previous=excluded.previous""",
                      (iso(e.time), e.currency, e.title, e.impact, e.actual, e.forecast, e.previous, e.source))
            n += 1
    return n


def events_between(db: Database, start: datetime, end: datetime) -> list[EconomicEvent]:
    rows = db.q("SELECT * FROM economic_events WHERE event_time BETWEEN ? AND ? ORDER BY event_time",
                (iso(start), iso(end)))
    return [EconomicEvent(parse_iso(r["event_time"]), r["currency"], r["title"], r["impact"], r["source"],
                          r["actual"], r["forecast"], r["previous"]) for r in rows]


def upcoming_events(db: Database, now: datetime, days: int = 7) -> list[EconomicEvent]:
    return events_between(db, now - timedelta(hours=12), now + timedelta(days=days))


# ---------------------------------------------------------------- analyses & reports
def save_analysis(db: Database, symbol: str, payload: dict, as_of: datetime) -> None:
    db.run("""INSERT INTO analyses(symbol, payload, as_of, created_at) VALUES (?,?,?,?)
              ON CONFLICT(symbol) DO UPDATE SET payload=excluded.payload, as_of=excluded.as_of,
              created_at=excluded.created_at""",
           (symbol, json.dumps(payload, ensure_ascii=False), iso(as_of), iso(utcnow())))


def get_analysis(db: Database, symbol: str) -> dict | None:
    return row_to_dict(db.one("SELECT * FROM analyses WHERE symbol=?", (symbol.upper(),)), ("payload",))


def list_analyses(db: Database) -> list[dict]:
    return [row_to_dict(r, ("payload",)) for r in db.q("SELECT * FROM analyses ORDER BY symbol")]


def save_report(db: Database, kind: str, language: str, generator: str, content: str, data: dict,
                data_as_of: datetime | None) -> int:
    return db.insert_id("""INSERT INTO reports(created_at, kind, language, generator, content, data, data_as_of)
                           VALUES (?,?,?,?,?,?,?)""",
                        (iso(utcnow()), kind, language, generator, content, json.dumps(data, ensure_ascii=False),
                         iso(data_as_of)))


def latest_report(db: Database) -> dict | None:
    return row_to_dict(db.one("SELECT * FROM reports ORDER BY id DESC LIMIT 1"), ("data",))


def last_report_on(db: Database, kind: str, day: str) -> dict | None:
    return row_to_dict(db.one("SELECT * FROM reports WHERE kind=? AND substr(created_at,1,10)=? "
                              "ORDER BY id DESC LIMIT 1", (kind, day)), ("data",))


# ---------------------------------------------------------------- provider health
def record_provider(db: Database, provider: str, ok: bool, error: str | None = None) -> None:
    now = utcnow()
    day = now.date().isoformat()
    row = db.one("SELECT * FROM provider_health WHERE provider=?", (provider,))
    calls = (row["calls_today"] + 1) if row and row["day"] == day else 1
    if ok:
        db.run("""INSERT INTO provider_health(provider, ok, last_success, calls_today, day) VALUES (?,1,?,?,?)
                  ON CONFLICT(provider) DO UPDATE SET ok=1, last_success=excluded.last_success,
                  calls_today=excluded.calls_today, day=excluded.day""", (provider, iso(now), calls, day))
    else:
        db.run("""INSERT INTO provider_health(provider, ok, last_error, last_error_at, calls_today, day)
                  VALUES (?,0,?,?,?,?) ON CONFLICT(provider) DO UPDATE SET ok=0, last_error=excluded.last_error,
                  last_error_at=excluded.last_error_at, calls_today=excluded.calls_today, day=excluded.day""",
               (provider, (error or "")[:500], iso(now), calls, day))


def provider_status(db: Database) -> list[dict]:
    return [dict(r) for r in db.q("SELECT * FROM provider_health ORDER BY provider")]


# ---------------------------------------------------------------- devices & journal
def add_device(db: Database, token: str, platform: str = "android") -> None:
    db.run("INSERT INTO devices(token, platform, created_at) VALUES (?,?,?) ON CONFLICT(token) DO NOTHING",
           (token, platform, iso(utcnow())))


def device_tokens(db: Database) -> list[str]:
    return [r["token"] for r in db.q("SELECT token FROM devices")]


def remove_device(db: Database, token: str) -> None:
    db.run("DELETE FROM devices WHERE token=?", (token,))


def add_journal(db: Database, entry: dict) -> int:
    cols = ["signal_id", "symbol", "direction", "lots", "entry", "stop_loss", "risk_amount", "opened_at", "note"]
    return db.insert_id(f"INSERT INTO journal({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                        tuple(entry.get(c) for c in cols))


def close_journal(db: Database, jid: int, pnl: float, closed_at: datetime) -> bool:
    return db.run("UPDATE journal SET pnl=?, closed_at=? WHERE id=? AND closed_at IS NULL",
                  (pnl, iso(closed_at), jid)).rowcount > 0


def list_journal(db: Database, open_only: bool = False, limit: int = 200) -> list[dict]:
    sql = "SELECT * FROM journal" + (" WHERE closed_at IS NULL" if open_only else "") + " ORDER BY id DESC LIMIT ?"
    return [dict(r) for r in db.q(sql, (limit,))]


def journal_today(db: Database, now: datetime) -> tuple[int, float]:
    day = now.date().isoformat()
    r = db.one("""SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN closed_at IS NOT NULL THEN pnl END),0) p
                  FROM journal WHERE substr(opened_at,1,10)=?""", (day,))
    return int(r["n"]), float(r["p"])
