"""Trade notification titles, attributed by stable strategy ID only."""
from __future__ import annotations

PROVIDER_NAMES = {
    "trend_targets": "Haitham Target Trend",
    "haitham_iron_stops": "Haitham Iron Stops",
    "smc_zones": "تحليل المناطق",
}


def trade_title(strategy_id: str | None, event: str, symbol: str) -> str:
    provider = PROVIDER_NAMES.get(strategy_id, "المصدر غير محدد")
    return f"{provider} | {event} | {symbol}"
