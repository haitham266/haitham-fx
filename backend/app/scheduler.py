"""Minimal asyncio scheduler (no external dependency).

Jobs: market scan, signal tracking, calendar refresh + news alerts, FCM push, daily report.
Each job is isolated: an exception is logged and the loop continues.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from .db import repo
from .providers.calendar import fetch_calendar

log = logging.getLogger(__name__)


class Scheduler:
    def __init__(self, state):
        self.state = state
        self._tasks: list[asyncio.Task] = []
        self.last_run: dict[str, str] = {}
        self.last_error: dict[str, str] = {}

    def start(self) -> None:
        s = self.state.settings
        self._tasks = [
            asyncio.create_task(self._loop("calendar", self.calendar, s.calendar_interval_min * 60, initial=1)),
            asyncio.create_task(self._loop("scan", self.scan, None, initial=5)),
            asyncio.create_task(self._loop("track", self.track, s.track_interval_min * 60, initial=30)),
            asyncio.create_task(self._loop("push", self.push, 60, initial=40)),
            asyncio.create_task(self._loop("iron_receiver", self.iron_receiver,
                                           s.iron_receiver_poll_sec, initial=10)),
            asyncio.create_task(self._loop("daily_report", self.daily_report, 60, initial=60)),
        ]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _loop(self, name, fn, interval_s, initial=0):
        await asyncio.sleep(initial)
        while True:
            try:
                await fn()
                self.last_run[name] = datetime.now(timezone.utc).isoformat()
                self.last_error.pop(name, None)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # keep the loop alive
                log.exception("job %s failed", name)
                self.last_error[name] = f"{type(e).__name__}: {e}"
            if interval_s is None:  # scan interval is user-configurable at runtime
                interval = repo.get_settings(self.state.db)["scan"]["interval_min"] * 60
            else:
                interval = interval_s
            await asyncio.sleep(max(30, interval))

    async def calendar(self):
        from .services.notifier import queue_news_alerts
        try:
            events = await fetch_calendar(self.state.settings.calendar_url)
            repo.upsert_events(self.state.db, events)
            repo.record_provider(self.state.db, "calendar", True)
        except Exception as e:
            repo.record_provider(self.state.db, "calendar", False, str(e))
            raise
        finally:
            queue_news_alerts(self.state.db, datetime.now(timezone.utc))

    async def scan(self):
        await self.state.run_scan()

    async def track(self):
        from .services.signal_tracker import track_all
        async with self.state.lock:
            await track_all(self.state.db, self.state.md)

    async def push(self):
        from .services.notifier import fcm, queue_news_alerts
        queue_news_alerts(self.state.db, datetime.now(timezone.utc))
        await fcm.push_pending(self.state.db)

    async def iron_receiver(self):
        from .services.iron_receiver import poll_once
        await poll_once(self.state.db, self.state.settings)

    async def daily_report(self):
        from .services.reports import generate
        now = datetime.now(timezone.utc)
        hhmm = repo.get_settings(self.state.db)["report"]["daily_time_utc"]
        h, m = (int(x) for x in hhmm.split(":"))
        if (now.hour, now.minute) < (h, m):
            return
        if repo.last_report_on(self.state.db, "daily", now.date().isoformat()):
            return
        async with self.state.lock:
            await generate(self.state.db, now, kind="daily")
