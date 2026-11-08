"""Application state shared by API routes and the scheduler."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from .config import Settings
from .db import repo
from .db.database import Database
from .providers.registry import build_providers
from .providers.macro import MacroClient
from .services.macro import MacroService
from .services.market_data import MarketDataService


class AppState:
    def __init__(self, settings: Settings, db: Database | None = None, providers=None):
        self.settings = settings
        self.db = db or Database(settings.database_path)
        repo.seed_assets(self.db)
        self.providers = providers if providers is not None else build_providers(settings)
        self.md = MarketDataService(self.db, self.providers)
        self.macro_client = MacroClient(settings.alphavantage_api_key, settings.fmp_api_key)
        self.macro = MacroService(self.db, self.macro_client)
        self.lock = asyncio.Lock()
        self.last_scan: dict | None = None
        self.scheduler = None

    async def run_scan(self, symbols: list[str] | None = None) -> dict:
        from .services import market_context
        from .services.scanner import scan
        async with self.lock:
            await self.macro.refresh()
            ctx = await market_context.build(self.md, self.macro.snapshot())
            summary = await scan(self.db, self.md, datetime.now(timezone.utc), symbols, context=ctx)
            await self.refresh_briefs()
        self.last_scan = summary.to_dict()
        return self.last_scan

    async def refresh_briefs(self, force: bool = False, symbols: list[str] | None = None) -> None:
        """AI brief per configured symbol (rate-limited inside ai_analyst.brief)."""
        from datetime import timedelta
        from .services import ai_analyst
        cfg = repo.get_settings(self.db)["ai"]
        if not ai_analyst.enabled(cfg):
            return
        macro = self.macro.snapshot()
        for sym in symbols or cfg.get("brief_symbols", []):
            a = repo.get_analysis(self.db, sym)
            if not a:
                continue
            analysis = {"symbol": a["symbol"], "as_of": a["as_of"], **a["payload"]}
            opens = repo.list_signals(self.db, symbol=sym, statuses=["CONFIRMED", "PENDING", "ACTIVE"], limit=5)
            await ai_analyst.brief(self.db, sym, analysis, macro, opens,
                                   timedelta(minutes=cfg.get("brief_interval_min", 60)), force=force)

    async def close(self) -> None:
        await self.macro_client.close()
        for p in self.providers:
            await p.close()
        self.db.close()
