"""Track-record statistics. Reported in R and money after costs, plus win-rate defined honestly:
a trade is a win only if its FINAL result (all partials, after costs) is positive."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from ..db import repo
from ..db.database import Database
from ..engine.backtest import stats_from_r


def performance(db: Database, now: datetime, *, days: int | None = None, symbol: str | None = None,
                asset_class: str | None = None, strategy: str | None = None) -> dict:
    since = now - timedelta(days=days) if days else None
    rows = repo.closed_results(db, symbol=symbol, since=since, asset_class=asset_class)
    def matches(row):
        payload = row.get('payload') or {}
        if isinstance(payload, str):
            payload = json.loads(payload)
        key = payload.get('strategy', 'smc_zones')
        return key == strategy if strategy else key != 'haitham_iron_stops'
    rows = [r for r in rows if matches(r)]
    stats = stats_from_r([r["result_r"] or 0.0 for r in rows])
    risk = repo.get_settings(db)["risk"]["risk_per_trade"]
    out = stats.to_dict(risk)
    by_grade: dict[str, list[float]] = {}
    for r in rows:
        by_grade.setdefault(r["grade"], []).append(r["result_r"] or 0.0)
    out["by_grade"] = {g: stats_from_r(v).to_dict(risk) for g, v in sorted(by_grade.items())}
    out["cancelled_or_expired"] = len([r for r in repo.list_signals(db, statuses=["CANCELLED", "EXPIRED"], since=since,
                                                       symbol=symbol, limit=100000) if matches(r)])
    out["period_days"] = days
    out["note"] = "النتائج بالـR بعد الـSpread والعمولة؛ الصفقة رابحة فقط إذا كانت نتيجتها النهائية موجبة."
    return out
