"""Iron Stops channel receiver tests. All posts are fixtures; nothing touches live Telegram.

The entry/close/report texts below are transcribed from the owner's channel screen recording
(2026-11-24): real rec 1 + rec 2 entries, real rec 2 close, real message-840 rec 1 close, and
the daily performance report.
"""
import asyncio
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.db import repo
from app.db.database import utcnow
from app.services.iron_receiver import (
    CHANNEL_ID,
    IgnorePost,
    Quarantine,
    WebhookConflict,
    apply_update,
    parse_channel_post,
    poll_once,
    receiver_status,
)
from app.services.iron_stops_channel import current, history, seed
from tests.dbutil import new_db

ENTRY_1 = """📌 التوصية رقم 1
الوقت: 2026-11-23 AM 05:00
الزوج: XAUUSD
الصفقة: بيع
سعر الدخول: 3591.56
وقف الخسارة: 3695.05
الهدف: 3539.81"""

CLOSE_2 = """📌 التوصية رقم 2 اغلقت بربح 194.9 نقطة
الوقت: 2026-11-24 AM 10:26
الزوج: XAUUSD
النتيجة: 19.49 $"""

CLOSE_1 = """📌 التوصية رقم 1 اغلقت بربح 2.7 نقطة
الوقت: 2026-11-24 PM 05:30
الزوج: XAUUSD
النتيجة: 0.27 $"""

DAILY_REPORT = """📊 تقرير الأداء اليومي
الربح الإجمالي: 0.00 $
حالة السوق: نشط ومنتظم"""

LOSS_CLOSE = """📌 التوصية رقم 3 اغلقت بخسارة 30.5 نقطة
الوقت: 2026-11-25 AM 09:15
الزوج: XAUUSD
النتيجة: -3.05 $"""


def ts(y, mo, d, h, mi):
    return int(datetime(y, mo, d, h, mi, tzinfo=timezone.utc).timestamp())


def upd(update_id, text, message_id, date_ts, kind="channel_post", chat_id=CHANNEL_ID):
    return {"update_id": update_id,
            kind: {"message_id": message_id, "date": date_ts, "text": text,
                   "chat": {"id": chat_id, "type": "channel", "username": "goldhotzone"}}}


def notifs(db):
    return repo.notifications_after(db, 0)


# ---------------------------------------------------------------------- parser
def test_parse_real_entry():
    ev = parse_channel_post(ENTRY_1)
    assert ev["kind"] == "entry" and ev["event_type"] == "OPEN"
    assert ev["recommendation_number"] == "1" and ev["direction"] == "SELL"
    assert ev["entry"] == 3591.56 and ev["stop_loss"] == 3695.05 and ev["take_profit"] == 3539.81
    assert ev["posted_open_local"] == "2026-11-23T05:00:00"
    assert ev["text_time_raw"] == "2026-11-23 AM 05:00"


def test_parse_real_closes():
    ev = parse_channel_post(CLOSE_1)
    assert ev["kind"] == "close" and ev["event_type"] == "CLOSE_UNKNOWN"  # no reason word
    assert ev["outcome"] == "profit" and ev["points"] == 2.7 and ev["money"] == 0.27
    assert ev["currency_symbol"] == "$" and ev["posted_close_local"] == "2026-11-24T17:30:00"
    ev2 = parse_channel_post(CLOSE_2)
    assert ev2["points"] == 194.9 and ev2["money"] == 19.49
    assert ev2["posted_close_local"] == "2026-11-24T10:26:00"


def test_parse_loss_close_accepted_but_marked_unverified():
    ev = parse_channel_post(LOSS_CLOSE)
    assert ev["outcome"] == "loss" and ev["points"] == 30.5 and ev["money"] == -3.05
    assert ev["wording_verified"] is False


def test_close_reason_only_from_explicit_words():
    target = parse_channel_post(CLOSE_1.replace("اغلقت بربح 2.7 نقطة", "اغلقت بربح 2.7 نقطة على الهدف"))
    assert target["event_type"] == "CLOSE_TARGET"
    stop = parse_channel_post(LOSS_CLOSE.replace("بخسارة 30.5 نقطة", "بخسارة 30.5 نقطة (ستوب)"))
    assert stop["event_type"] == "CLOSE_STOP"


def test_daily_report_is_ignored_not_quarantined():
    with pytest.raises(IgnorePost):
        parse_channel_post(DAILY_REPORT)


def test_unrecognized_post_quarantines():
    with pytest.raises(Quarantine):
        parse_channel_post("التوصية رقم 9\nالزوج: XAUUSD\nشيء آخر تماماً")


# ---------------------------------------------------------------------- apply
def _seeded(db):
    manifest = json.loads(
        (Path(__file__).parents[2] / "fixtures" / "iron_stops_owner_seed.pending.json").read_text())
    seed(db, manifest)


def test_silent_import_reconciles_seeded_open_trade_without_notifying():
    db = new_db()
    _seeded(db)
    # Receiver enabled AFTER the post's Telegram time: message 840 (15:30 UTC) imports silently.
    assert apply_update(db, upd(728601284, CLOSE_1, 840, ts(2026, 11, 24, 15, 30)),
                        now=datetime(2026, 11, 24, 19, 0, tzinfo=timezone.utc)) == "applied"
    trades = {t["recommendation_number"]: t for t in history(db)["trades"]}
    close = trades["1"]["reported_close"]
    assert trades["1"]["status"] == "CLOSED"
    assert close["reported_points"] == 2.7 and close["reported_money"] == 0.27
    assert close["exit_price"] is None and close["target_hit"] is None  # never invented
    assert not notifs(db)
    ev = repo.channel_events(db)[0]
    assert ev["parse_status"] == "applied" and ev["notified"] == 0
    assert repo.get_runtime(db, "_runtime_iron_receiver")["last_update_id"] == 728601284
    db.close()


def test_fresh_entry_notifies_with_provider_envelope():
    db = new_db()
    apply_update(db, upd(1, ENTRY_1, 900, ts(2026, 11, 24, 19, 0)),
                 now=datetime(2026, 11, 24, 0, 0, tzinfo=timezone.utc))
    n = notifs(db)
    assert len(n) == 1
    assert n[0]["provider_id"] == "haitham_iron_stops" and n[0]["event_type"] == "OPEN"
    assert n[0]["signal_id"] is None
    assert n[0]["source_trade_key"] == "goldhotzone:rec:1:2026-11-23T05:00:00"
    assert n[0]["title"].startswith("Haitham Iron Stops |")
    sig = current(db)["signal"]
    assert sig["direction"] == "SELL" and sig["entry"] == 3591.56
    assert sig["source_event_at"] is not None and sig["source_message_id"] == 900
    db.close()


def test_open_then_close_one_notification_each_and_dedup():
    db = new_db()
    t0 = datetime(2026, 11, 24, 0, 0, tzinfo=timezone.utc)
    apply_update(db, upd(1, ENTRY_1, 900, ts(2026, 11, 24, 19, 0)), now=t0)
    apply_update(db, upd(2, CLOSE_1, 901, ts(2026, 11, 24, 20, 0)), now=t0)
    assert apply_update(db, upd(2, CLOSE_1, 901, ts(2026, 11, 24, 20, 0)), now=t0) == "duplicate"
    n = notifs(db)
    assert [x["event_type"] for x in n] == ["OPEN", "CLOSE_UNKNOWN"]
    assert history(db)["trades"][0]["status"] == "CLOSED"
    db.close()


def test_close_without_open_quarantines():
    db = new_db()
    assert apply_update(db, upd(1, CLOSE_1, 840, ts(2026, 11, 24, 15, 30)), now=utcnow()) \
        == "quarantined"
    ev = repo.quarantined_channel_events(db)[0]
    assert ev["quarantine_reason"] == "close_without_open"
    assert not notifs(db) and not history(db)["trades"]
    db.close()


def test_duplicate_open_number_conflicts_without_touching_trade():
    db = new_db()
    t0 = datetime(2026, 11, 24, 0, 0, tzinfo=timezone.utc)
    apply_update(db, upd(1, ENTRY_1, 900, ts(2026, 11, 24, 19, 0)), now=t0)
    changed = ENTRY_1.replace("3591.56", "3600.00")
    assert apply_update(db, upd(2, changed, 901, ts(2026, 11, 24, 19, 5)), now=t0) == "conflict"
    assert current(db)["signal"]["entry"] == 3591.56
    assert len(notifs(db)) == 1
    db.close()


def test_edit_changing_applied_event_conflicts_and_never_rewrites():
    db = new_db()
    t0 = datetime(2026, 11, 24, 0, 0, tzinfo=timezone.utc)
    apply_update(db, upd(1, ENTRY_1, 900, ts(2026, 11, 24, 19, 0)), now=t0)
    edited = ENTRY_1.replace("3591.56", "3600.00")
    assert apply_update(db, upd(2, edited, 900, ts(2026, 11, 24, 19, 10),
                                kind="edited_channel_post"), now=t0) == "conflict"
    assert current(db)["signal"]["entry"] == 3591.56
    assert repo.quarantined_channel_events(db)[0]["quarantine_reason"] \
        == "edit_changes_applied_event"
    assert len(notifs(db)) == 1
    db.close()


def test_harmless_edit_is_duplicate():
    db = new_db()
    t0 = datetime(2026, 11, 24, 0, 0, tzinfo=timezone.utc)
    apply_update(db, upd(1, ENTRY_1, 900, ts(2026, 11, 24, 19, 0)), now=t0)
    assert apply_update(db, upd(2, ENTRY_1 + " ✅", 900, ts(2026, 11, 24, 19, 10),
                                kind="edited_channel_post"), now=t0) == "duplicate"
    assert len(notifs(db)) == 1
    db.close()


def test_foreign_channel_is_never_stored():
    db = new_db()
    assert apply_update(db, upd(1, ENTRY_1, 900, ts(2026, 11, 24, 19, 0),
                                chat_id=-1009999999999), now=utcnow()) == "skipped_foreign"
    assert not repo.channel_events(db) and not history(db)["trades"]
    assert repo.get_runtime(db, "_runtime_iron_receiver")["last_update_id"] == 1
    db.close()


def test_daily_report_update_is_recorded_ignored():
    db = new_db()
    assert apply_update(db, upd(1, DAILY_REPORT, 900, ts(2026, 11, 24, 12, 0)), now=utcnow()) \
        == "ignored"
    assert not repo.quarantined_channel_events(db) and not notifs(db)
    db.close()


# ---------------------------------------------------------------------- polling
class _Cfg:
    iron_receiver_enabled = True
    iron_receiver_bot_token = "test-token"
    iron_receiver_poll_sec = 25


def test_poll_once_consumes_and_advances():
    db = new_db()
    fetched = {}

    async def fake(token, offset, timeout_s):
        fetched.update(token=token, offset=offset)
        return [upd(10, ENTRY_1, 900, ts(2026, 11, 24, 19, 0))]

    assert asyncio.run(poll_once(db, _Cfg(), fetcher=fake)) == 1
    assert fetched["offset"] == 1
    assert repo.get_runtime(db, "_runtime_iron_receiver")["last_update_id"] == 10
    assert len(notifs(db)) == 1
    db.close()


def test_poll_once_pauses_on_webhook_conflict():
    db = new_db()

    async def conflict(token, offset, timeout_s):
        raise WebhookConflict("getUpdates conflict: a webhook is set")

    assert asyncio.run(poll_once(db, _Cfg(), fetcher=conflict)) == 0
    state = repo.get_runtime(db, "_runtime_iron_receiver")
    assert state["paused"] is True and "webhook" in state["last_error"]
    assert receiver_status(db, _Cfg())["automation_status"] == "receiver_paused"
    db.close()


def test_poll_once_disabled_is_noop():
    class Off(_Cfg):
        iron_receiver_enabled = False

    db = new_db()
    assert asyncio.run(poll_once(db, Off(), fetcher=None)) == 0
    assert repo.get_runtime(db, "_runtime_iron_receiver") is None
    assert receiver_status(db)["automation_status"] == "receiver_not_enabled"
    db.close()


# ---------------------------------------------------------------------- schema migration
def test_existing_database_gains_provider_columns(tmp_path):
    path = str(tmp_path / "old.db")
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT, dedupe_key TEXT NOT NULL UNIQUE,
        kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
        signal_id INTEGER, created_at TEXT NOT NULL, pushed INTEGER NOT NULL DEFAULT 0)""")
    conn.execute("INSERT INTO notifications(dedupe_key,kind,title,body,created_at) "
                 "VALUES ('old:1','NEWS','t','b','2026-11-24T00:00:00+00:00')")
    conn.commit()
    conn.close()
    from app.db.database import Database
    db = Database(path)  # migrate() must add the new columns and keep the old row
    nid = repo.add_notification(db, "iron:k:OPEN", "TRADE_EVENT", "t", "b", None,
                                provider_id="haitham_iron_stops",
                                source_trade_key="goldhotzone:rec:1:x", event_type="OPEN")
    rows = repo.notifications_after(db, 0)
    assert len(rows) == 2 and nid is not None
    old = next(r for r in rows if r["dedupe_key"] == "old:1")
    assert old["provider_id"] is None  # legacy row: null provider envelope
    new = next(r for r in rows if r["dedupe_key"] == "iron:k:OPEN")
    assert new["provider_id"] == "haitham_iron_stops" and new["event_type"] == "OPEN"
    db.close()
