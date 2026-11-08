"""Application state shared by API routes and the scheduler."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from .config import Settings
from .db import repo
from .db.database import Database
from .providers.registry import build_providers
from .services.market_data import MarketDataService


class AppState:
    def __init__(self, settings: Settings, db: Database | None = None, providers=None):
        self.settings = settings
        self.db = db or Database(settings.database_path)
        repo.seed_assets(self.db)
        self.providers = providers if providers is not None else build_providers(settings)
        self.md = MarketDataService(self.db, self.providers)
        self.lock = asyncio.Lock()
        self.last_scan: dict | None = None
        self.scheduler = None

    async def run_scan(self, symbols: list[str] | None = None) -> dict:
        from .services.scanner import scan
        async with self.lock:
            summary = await scan(self.db, self.md, datetime.now(timezone.utc), symbols)
        self.last_scan = summary.to_dict()
        return self.last_scan

    async def close(self) -> None:
        for p in self.providers:
            await p.close()
        self.db.close()
