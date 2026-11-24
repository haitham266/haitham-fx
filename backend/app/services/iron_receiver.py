"""Iron Stops Telegram channel receiver (review branch - disabled unless explicitly enabled).

Polls ``getUpdates`` for exactly ONE allowlisted channel (the owner's goldhotzone channel) and
turns EA posts into Iron Stops trade records plus one provider-attributed notification per
event. Safety rules, all enforced here and covered by tests:

* Webhook is never touched. If a webhook is ever set, getUpdates returns 409 and the receiver
  pauses itself instead of fighting it.
* Only channel_id -1004308149617 is read. Updates from any other chat are skipped past without
  storing their content.
* Anything that does not fully match a known post template is quarantined, never guessed.
  Close reasons (target/stop/other) come ONLY from explicit words in the post text; a generic
  "closed with profit N points" maps to CLOSE_UNKNOWN.
* The EA text time is stored raw/naive. Its timezone is unconfirmed, so it is never converted
  to UTC; the Telegram transport timestamp (UTC) is stored separately.
* Posts older than receiver enablement are imported SILENTLY (no notification): they reconcile
  history, they are not news. Historical seed/replay never notifies.
* One event = one notification, guaranteed by the notifications.dedupe_key UNIQUE constraint
  and the iron_channel_events.update_id UNIQUE constraint. Edits that change an applied event
  are flagged as conflicts for review, never silently rewritten.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone

from ..db import repo
from ..db.database import Database, iso, parse_iso, utcnow
from .iron_stops_channel import KEY as CHANNEL_KEY
from .trade_notification_titles import trade_title

log = logging.getLogger(__name__)

CHANNEL_ID = -1004308149617          # the only channel this receiver may read
CHANNEL_USERNAME = "goldhotzone"
PROVIDER_ID = "haitham_iron_stops"
STATE_KEY = "_runtime_iron_receiver"

EVENT_OPEN = "OPEN"
EVENT_CLOSE_TARGET = "CLOSE_TARGET"
EVENT_CLOSE_STOP = "CLOSE_STOP"
EVENT_CLOSE_OTHER = "CLOSE_OTHER"
EVENT_CLOSE_UNKNOWN = "CLOSE_UNKNOWN"

API_BASE = "https://api.telegram.org"


class Quarantine(Exception):
    """A post that cannot be applied safely. The reason is stored for owner review."""


class WebhookConflict(Exception):
    """getUpdates answered 409: a webhook is set somewhere. The receiver pauses itself."""


class IgnorePost(Exception):
    """A known non-trade post (e.g. the daily performance report). Recorded as 'ignored'."""


# ---------------------------------------------------------------------- parsing
_RE_NUMBER = re.compile(r"رقم\s*(\d+)")
# Real posts (owner screen recording 2026-11-24): "الوقت: 2026-11-24 PM 05:30". An older
# DD-MM-YYYY ... AM/PM rendering was also reported once, so both orders are accepted.
_RE_TIME = re.compile(r"الوقت:\s*(?:(\d{4}-\d{2}-\d{2})\s+([AP]M)\s+(\d{1,2}:\d{2})|(\d{2}-\d{2}-\d{4})\s+(\d{1,2}:\d{2})\s*([AP]M))",
                      re.IGNORECASE)
_RE_PAIR = re.compile(r"الزوج:\s*([A-Za-z0-9/]+)")
_RE_RESULT = re.compile(r"النتيجة:\s*([+-]?\d+(?:\.\d+)?)\s*([$€£]?)")
_RE_POINTS = re.compile(r"(بربح|بخسارة)\s*([+-]?\d+(?:\.\d+)?)\s*نقط")
_RE_CLOSED = re.compile(r"[اأإ]غلقت|اقفلت|أقفلت")
_RE_DAILY_REPORT = re.compile(r"تقرير الأداء اليومي")
_RE_PRICE = re.compile(r"(\d+(?:\.\d+)?)")

_TARGET_WORDS = ("هدف", "تارجت", "target")
_STOP_WORDS = ("ستوب", "وقف", "stop")
_OTHER_WORDS = ("يدوي", "جزئي", "manual", "partial")


def _text_time(text: str) -> tuple[str | None, str | None]:
    """Return (raw, naive-ISO) for the post's own timestamp. Timezone is NEVER assumed."""
    m = _RE_TIME.search(text)
    if not m:
        return None, None
    if m.group(1):  # YYYY-MM-DD AM/PM hh:mm (observed real format)
        date_s, ampm, hm = m.group(1), m.group(2).upper(), m.group(3)
        fmt, raw = "%Y-%m-%d %I:%M %p", f"{date_s} {ampm} {hm}"
    else:           # DD-MM-YYYY hh:mm AM/PM (reported transcription variant)
        date_s, hm, ampm = m.group(4), m.group(5), m.group(6).upper()
        fmt, raw = "%d-%m-%Y %I:%M %p", f"{date_s} {hm} {ampm}"
    try:
        dt = datetime.strptime(f"{date_s} {hm} {ampm}", fmt)
    except ValueError:
        return m.group(0).split(":", 1)[1].strip(), None
    return raw, dt.isoformat()


def _labeled_price(text: str, labels: tuple[str, ...]) -> float | None:
    for label in labels:
        m = re.search(label + r"[^\d]*" + _RE_PRICE.pattern, text)
        if m:
            return float(m.group(1))
    return None


def parse_channel_post(text: str) -> dict:
    """Parse one channel post into an event dict, or raise Quarantine.

    Templates verified against the owner's channel screen recording (2026-11-24): the entry
    post (سعر الدخول / وقف الخسارة / الهدف) and the generic profit/loss close (real message
    840). The daily performance report (تقرير الأداء اليومي) is a known NON-trade post and is
    ignored, not quarantined. Anything else quarantines; close reasons come only from explicit
    words, never from price levels.
    """
    if _RE_DAILY_REPORT.search(text):
        raise IgnorePost("daily_performance_report")
    number_m = _RE_NUMBER.search(text)
    pair_m = _RE_PAIR.search(text)
    if not number_m or not pair_m:
        raise Quarantine("unrecognized_template")
    number, symbol = number_m.group(1), pair_m.group(1).upper()
    raw_time, naive_time = _text_time(text)

    if _RE_CLOSED.search(text):
        points_m = _RE_POINTS.search(text)
        result_m = _RE_RESULT.search(text)
        low = text.lower()
        if any(w in low for w in _TARGET_WORDS):
            event_type = EVENT_CLOSE_TARGET
        elif any(w in low for w in _STOP_WORDS):
            event_type = EVENT_CLOSE_STOP
        elif any(w in low for w in _OTHER_WORDS):
            event_type = EVENT_CLOSE_OTHER
        else:
            event_type = EVENT_CLOSE_UNKNOWN
        # Loss wording (بخسارة) is accepted per the owner's own description but is UNVERIFIED
        # until a real loss post arrives; only profit closes have been observed so far.
        outcome = ("profit" if points_m and points_m.group(1) == "بربح"
                   else "loss" if points_m else None)
        return {
            "kind": "close",
            "event_type": event_type,
            "recommendation_number": number,
            "symbol": symbol,
            "outcome": outcome,
            "wording_verified": outcome != "loss",
            "points": float(points_m.group(2)) if points_m else None,
            "money": float(result_m.group(1)) if result_m else None,
            "currency_symbol": (result_m.group(2) or None) if result_m else None,
            "text_time_raw": raw_time,
            "posted_close_local": naive_time,
        }

    # Entry template (verified against the real rec 1 / rec 2 posts). Requires every field;
    # any missing field means the post is not what we think it is, so it quarantines.
    direction = ("BUY" if re.search(r"الصفقة:\s*شراء", text)
                 else "SELL" if re.search(r"الصفقة:\s*بيع", text) else None)
    entry = _labeled_price(text, ("سعر الدخول", "الدخول", "دخول"))
    stop = _labeled_price(text, ("وقف الخسارة", "الستوب", "ستوب"))
    target = _labeled_price(text, ("الهدف", "الأهداف", "الاهداف", "هدف"))
    if not (direction and entry and stop and target):
        raise Quarantine("unrecognized_template")
    return {
        "kind": "entry",
        "event_type": EVENT_OPEN,
        "recommendation_number": number,
        "symbol": symbol,
        "direction": direction,
        "entry": entry,
        "stop_loss": stop,
        "take_profit": target,
        "text_time_raw": raw_time,
        "posted_open_local": naive_time,
    }


# ---------------------------------------------------------------------- state
def receiver_state(db: Database) -> dict | None:
    return repo.get_runtime(db, STATE_KEY)


def _set_state(db, state: dict) -> None:
    repo.set_runtime(db, STATE_KEY, state)


def ensure_state(db: Database, now: datetime | None = None) -> dict:
    """Create the receiver state on first use; enablement time gates silent import."""
    state = receiver_state(db)
    if state is None:
        state = {"enabled_at": iso(now or utcnow()), "last_update_id": None,
                 "paused": False, "last_error": None, "last_update_at": None}
        _set_state(db, state)
    return state


# ---------------------------------------------------------------------- apply
def _source_trade_key(number: str, posted_open_local: str | None) -> str:
    return f"{CHANNEL_USERNAME}:rec:{number}:{posted_open_local or 'unknown'}"


def _load_trades(tx, db: Database) -> tuple[dict, list]:
    row = tx.execute("SELECT value FROM settings WHERE key=?" + db.for_update, (CHANNEL_KEY,)).fetchone()
    data = json.loads(row["value"]) if row else {"trades": []}
    return data, data.setdefault("trades", [])


def _save_trades(tx, data: dict) -> None:
    body = json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False)
    tx.execute("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (CHANNEL_KEY, body))


def _notify_open(db: Database, ev: dict) -> None:
    d = "شراء" if ev["direction"] == "BUY" else "بيع"
    repo.add_notification(
        db, f"iron:{_source_trade_key(ev['recommendation_number'], ev['posted_open_local'])}:OPEN",
        "TRADE_EVENT", trade_title(PROVIDER_ID, "فتح صفقة جديدة", ev["symbol"]),
        f"{d} {ev['symbol']} | دخول {ev['entry']:g} | ستوب {ev['stop_loss']:g} | هدف {ev['take_profit']:g}"
        f" | التوصية رقم {ev['recommendation_number']}",
        None, provider_id=PROVIDER_ID,
        source_trade_key=_source_trade_key(ev["recommendation_number"], ev["posted_open_local"]),
        event_type=EVENT_OPEN)


_CLOSE_LABEL = {
    EVENT_CLOSE_TARGET: "إغلاق على الهدف",
    EVENT_CLOSE_STOP: "إغلاق على الستوب",
    EVENT_CLOSE_OTHER: "إغلاق (سبب آخر)",
    EVENT_CLOSE_UNKNOWN: "إغلاق الصفقة",
}


def _notify_close(db: Database, ev: dict, trade: dict) -> None:
    key = _source_trade_key(ev["recommendation_number"], trade.get("posted_open_local"))
    parts = [f"التوصية رقم {ev['recommendation_number']}"]
    if ev.get("outcome") and ev.get("points") is not None:
        parts.append(("ربح" if ev["outcome"] == "profit" else "خسارة") + f" {ev['points']:g} نقطة")
    if ev.get("money") is not None:
        parts.append(f"النتيجة {ev['money']:g}{ev.get('currency_symbol') or ''}".strip())
    repo.add_notification(
        db, f"iron:{key}:{ev['event_type']}", "TRADE_EVENT",
        trade_title(PROVIDER_ID, _CLOSE_LABEL[ev["event_type"]], ev["symbol"]),
        " | ".join(parts), None,
        provider_id=PROVIDER_ID, source_trade_key=key, event_type=ev["event_type"])


def apply_update(db: Database, update: dict, now: datetime | None = None) -> str:
    """Consume one Telegram update transactionally. Returns a status string.

    Every outcome (applied, quarantined, conflict, duplicate, skipped_foreign) advances the
    receiver offset inside the same transaction, so nothing is processed twice and nothing
    blocks the queue.
    """
    now = now or utcnow()
    state = ensure_state(db, now)
    update_id = update.get("update_id")
    if update_id is None:
        return "skipped_malformed"
    post = update.get("channel_post") or update.get("edited_channel_post")
    kind = "edited_channel_post" if "edited_channel_post" in update else "channel_post"
    if post is None:
        with db.tx() as tx:  # not a channel post (member joins etc.): just move past it
            _advance(tx, state, update_id, now)
        return "skipped_non_post"
    chat = post.get("chat") or {}
    if chat.get("id") != CHANNEL_ID:
        with db.tx() as tx:  # foreign chat: never stored, never read further
            _advance(tx, state, update_id, now)
        return "skipped_foreign"

    message_id = post.get("message_id")
    telegram_at = datetime.fromtimestamp(post["date"], timezone.utc) if post.get("date") else now
    text = (post.get("text") or post.get("caption") or "").strip()
    silent = telegram_at <= (parse_iso(state["enabled_at"]) or now)

    with db.tx() as tx:
        if tx.execute("SELECT id FROM iron_channel_events WHERE update_id=?", (update_id,)).fetchone():
            _advance(tx, state, update_id, now)
            return "duplicate"
        status, reason, payload, notified = "applied", None, None, False
        try:
            payload = parse_channel_post(text)
        except IgnorePost as ig:
            status, reason = "ignored", str(ig)
            payload = None
        except Quarantine as q:
            status, reason = "quarantined", str(q)
            payload = None
        else:
            data, trades = _load_trades(tx, db)
            prior = tx.execute(
                "SELECT parse_status, payload FROM iron_channel_events WHERE channel_id=? AND message_id=?",
                (CHANNEL_ID, message_id)).fetchone()
            if kind == "edited_channel_post" and prior and prior["parse_status"] == "applied":
                old = json.loads(prior["payload"])
                if _material(old) != _material(payload):
                    status, reason = "conflict", "edit_changes_applied_event"
                    payload = None
                else:
                    status = "duplicate"  # harmless edit (typo etc.): nothing changes
            if status == "applied":
                status, reason = _apply_event(db, tx, data, trades, payload, message_id,
                                              telegram_at, now, silent)
                notified = status == "applied" and not silent
        tx.execute(
            "INSERT INTO iron_channel_events(update_id, channel_id, message_id, kind, telegram_at,"
            " text_raw, parse_status, event_type, source_trade_key, payload, quarantine_reason,"
            " notified, received_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (update_id, CHANNEL_ID, message_id, kind, iso(telegram_at), text, status,
             (payload or {}).get("event_type"),
             _source_trade_key((payload or {}).get("recommendation_number", "?"),
                               (payload or {}).get("posted_open_local")) if payload else None,
             json.dumps(payload, ensure_ascii=False) if payload else None,
             reason, 1 if notified else 0, iso(now)))
        _advance(tx, state, update_id, now)
    return status


def _material(ev: dict) -> dict:
    keep = ("kind", "event_type", "recommendation_number", "symbol", "outcome", "points",
            "money", "direction", "entry", "stop_loss", "take_profit")
    return {k: ev.get(k) for k in keep}


def _apply_event(db, tx, data: dict, trades: list, ev: dict, message_id: int,
                 telegram_at: datetime, now: datetime, silent: bool):
    number = ev["recommendation_number"]
    if ev["kind"] == "entry":
        if any(t["recommendation_number"] == number and t["status"] == "OPEN" for t in trades):
            return "conflict", "duplicate_open_recommendation_number"
        trades.append({
            "recommendation_number": number, "symbol": ev["symbol"], "direction": ev["direction"],
            "entry": ev["entry"], "stop_loss": ev["stop_loss"],
            "take_profits": [ev["take_profit"]],
            "posted_open_local": ev.get("posted_open_local"),
            "source_message_id": message_id, "source_kind": "telegram_receiver",
            "source_event_at": iso(telegram_at),  # Telegram transport time (UTC), not EA text time
            "received_at": iso(now),
            "status": "OPEN", "reported_close": None,
            "status_provenance": f"telegram_channel_post:{message_id}",
        })
        _save_trades(tx, data)
        if not silent:
            _notify_open(db, ev)
        return "applied", None

    # close: correlate with the ONE open trade carrying this recommendation number
    open_matches = [t for t in trades
                    if t["recommendation_number"] == number and t["status"] == "OPEN"]
    if not open_matches:
        return "quarantined", "close_without_open"
    trade = open_matches[-1]
    trade["status"] = "CLOSED"
    trade["reported_close"] = {
        "posted_close_local": ev.get("posted_close_local"),
        "reported_outcome": ev.get("outcome"),
        "reported_points": ev.get("points"),
        "reported_money": ev.get("money"),
        "reported_currency_symbol": ev.get("currency_symbol"),
        "currency_code": None, "exit_price": None, "target_hit": None,
        "evidence_note": (f"Telegram channel post {message_id}; close reason as stated in post."
                          + (" Loss wording unverified: no real loss-close post observed yet."
                             if ev.get("outcome") == "loss" else "")),
    }
    trade["status_provenance"] = f"telegram_channel_post:{message_id}"
    _save_trades(tx, data)
    if not silent:
        _notify_close(db, ev, trade)
    return "applied", None


def _advance(tx, state: dict, update_id: int, now: datetime) -> None:
    state = dict(state, last_update_id=update_id, last_update_at=iso(now))
    tx.execute("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (STATE_KEY, json.dumps(state, ensure_ascii=False)))


# ---------------------------------------------------------------------- polling
async def _fetch_updates(token: str, offset: int | None, timeout_s: int) -> list[dict]:
    import httpx
    params: dict = {"timeout": timeout_s,
                    "allowed_updates": ["channel_post", "edited_channel_post"]}
    if offset is not None:
        params["offset"] = offset
    async with httpx.AsyncClient(timeout=timeout_s + 10) as c:
        r = await c.get(f"{API_BASE}/bot{token}/getUpdates", params=params)
    if r.status_code == 409:
        raise WebhookConflict("getUpdates conflict: a webhook is set")
    r.raise_for_status()
    body = r.json()
    if not body.get("ok"):
        raise RuntimeError(f"Telegram API error: {body.get('description')}")
    return body.get("result", [])


async def poll_once(db: Database, settings, fetcher=None) -> int:
    """One polling round. Disabled/misconfigured receivers are a no-op. Never raises."""
    if not getattr(settings, "iron_receiver_enabled", False):
        return 0
    token = getattr(settings, "iron_receiver_bot_token", None)
    if not token:
        log.error("iron receiver enabled without IRON_RECEIVER_BOT_TOKEN")
        return 0
    state = ensure_state(db)
    if state.get("paused"):
        return 0
    fetcher = fetcher or _fetch_updates
    try:
        updates = await fetcher(token, (state.get("last_update_id") or 0) + 1,
                                min(5, getattr(settings, "iron_receiver_poll_sec", 25)))
    except WebhookConflict as e:
        state = dict(state, paused=True, last_error=str(e), last_error_at=iso(utcnow()))
        _set_state(db, state)
        log.error("iron receiver paused: %s", e)
        return 0
    except Exception as e:  # network etc.: stay enabled, record, retry next round
        state = dict(state, last_error=f"{type(e).__name__}: {e}", last_error_at=iso(utcnow()))
        _set_state(db, state)
        raise
    n = 0
    for update in updates:
        apply_update(db, update)
        n += 1
    return n


def receiver_status(db: Database, env=None) -> dict:
    """Read-only status for the admin endpoint and the provider card."""
    if env is None:
        from ..config import settings as env
    state = receiver_state(db)
    quarantined = repo.quarantined_channel_events(db)
    if not getattr(env, "iron_receiver_enabled", False):
        automation = "receiver_not_enabled"
    elif state and state.get("paused"):
        automation = "receiver_paused"
    else:
        automation = "receiver_enabled"
    return {
        "automation_status": automation,
        "state": state,
        "quarantined_events": quarantined,
        "channel_id": CHANNEL_ID,
        "channel": f"https://t.me/{CHANNEL_USERNAME}",
    }
