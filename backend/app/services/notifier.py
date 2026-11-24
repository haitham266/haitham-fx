"""Notification delivery.

Every notification is first written to the `notifications` table with a unique dedupe key, so
the same event can never be announced twice. Delivery paths:
  1. Polling (always on): the app's WorkManager job calls GET /api/notifications?after_id=N.
  2. Firebase Cloud Messaging (optional): if FCM_SERVICE_ACCOUNT_FILE is set, queued rows are
     pushed with the FCM HTTP v1 API.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta

from ..config import settings as env
from ..db import repo
from ..db.database import Database

log = logging.getLogger(__name__)


def queue_news_alerts(db: Database, now: datetime) -> int:
    s = repo.get_settings(db)["notifications"]
    if not s["news"]:
        return 0
    lead = timedelta(minutes=s["news_lead_min"])
    watched = set()
    from ..engine.news import currencies_for
    for a in repo.list_assets(db, enabled_only=True):
        watched.update(currencies_for(a["symbol"]))
    n = 0
    for e in repo.events_between(db, now, now + lead):
        if e.impact != "HIGH" or e.currency not in watched:
            continue
        key = f"news:{e.time.isoformat()}:{e.currency}:{e.title}"
        if repo.add_notification(db, key, "NEWS", f"خبر عالي التأثير بعد قليل: {e.currency}",
                                 f"{e.title} — {e.time:%H:%M} UTC" + (f" | التوقع {e.forecast}" if e.forecast else "")):
            n += 1
    return n


class FcmSender:
    def __init__(self, service_account_file: str | None):
        self.file = service_account_file
        self._creds = None
        self._project = None

    @property
    def enabled(self) -> bool:
        return bool(self.file)

    def _token(self) -> str:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
        if self._creds is None:
            self._creds = service_account.Credentials.from_service_account_file(
                self.file, scopes=["https://www.googleapis.com/auth/firebase.messaging"])
            with open(self.file, encoding="utf-8") as f:
                self._project = json.load(f)["project_id"]
        if not self._creds.valid:
            self._creds.refresh(Request())
        return self._creds.token

    async def push_pending(self, db: Database) -> int:
        if not self.enabled:
            return 0
        rows = repo.unpushed(db)
        tokens = repo.device_tokens(db)
        if not rows:
            return 0
        if not tokens:
            repo.mark_pushed(db, [r["id"] for r in rows])
            return 0
        import httpx
        token = self._token()
        url = f"https://fcm.googleapis.com/v1/projects/{self._project}/messages:send"
        sent = 0
        async with httpx.AsyncClient(timeout=15) as c:
            for r in rows:
                for t in tokens:
                    msg = {"message": {"token": t,
                                       "notification": {"title": r["title"], "body": r["body"]},
                                       "data": {"id": str(r["id"]), "kind": r["kind"],
                                                "signal_id": str(r["signal_id"] or ""),
                                                "provider_id": r.get("provider_id") or "",
                                                "source_trade_key": r.get("source_trade_key") or "",
                                                "event_type": r.get("event_type") or ""},
                                       "android": {"priority": "high"}}}
                    resp = await c.post(url, json=msg, headers={"Authorization": f"Bearer {token}"})
                    if resp.status_code == 404:
                        repo.remove_device(db, t)   # unregistered token
                    elif resp.status_code < 300:
                        sent += 1
                    else:
                        log.warning("FCM error %s: %s", resp.status_code, resp.text[:200])
        repo.mark_pushed(db, [r["id"] for r in rows])
        return sent


fcm = FcmSender(env.fcm_service_account_file)
