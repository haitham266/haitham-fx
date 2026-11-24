"""FastAPI entry point:  uvicorn app.main:app --host 0.0.0.0 --port 8000"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api.accounts import router as accounts_router
from .api.routes import router
from .config import Settings, settings
from .scheduler import Scheduler
from .logging_config import quiet_http_logging
from .state import AppState


def create_app(cfg: Settings | None = None, app_state: AppState | None = None) -> FastAPI:
    cfg = cfg or settings
    logging.basicConfig(level=cfg.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    quiet_http_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        st = app_state or AppState(cfg)
        app.state.app = st
        if cfg.enable_scheduler:
            st.scheduler = Scheduler(st)
            st.scheduler.start()
        yield
        if st.scheduler:
            await st.scheduler.stop()
        await st.close()

    app = FastAPI(title="TRADER INTELLIGENCE API", version="1.0.0", lifespan=lifespan,
                  description="Market analysis & recommendations. No order execution.")
    app.include_router(router)
    app.include_router(accounts_router)
    return app


app = create_app()
