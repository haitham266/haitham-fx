"""Default watch-list with provider symbol mappings and typical contract specifications.

IMPORTANT
* Symbols are NOT assumed identical across providers — each provider has its own mapping.
  `None` means the provider does not offer that instrument (or not on the free plan); the
  asset is then reported as "no data source" instead of being filled with fake prices.
* Contract specs below are common retail values and are marked unverified (spec_verified=0).
  Index CFD contract sizes in particular differ between brokers and account regions — confirm
  them in your FOREX.com platform (Market Info) and edit them in the app before relying on lots.
* tv_oanda / tv_forexcom are TradingView chart symbols for the embedded chart widget
  (display only — TradingView data is never scraped). BTC uses Bitstamp on both.
* OANDA BTC_USD availability depends on the OANDA account region.
* FOREX.com market names are resolved through its market-search endpoint at runtime; the
  names here are search terms, and the resolved MarketId is cached.
"""
from __future__ import annotations

# Full multi-timeframe set (OANDA / FOREX.com have no tight daily quota). If you run on the
# Twelve Data free plan (800 calls/day), reduce timeframes per asset and set scan interval to 30.
ALL_TFS = ["MN", "W1", "D1", "H4", "H1", "M30", "M15", "M5"]
DEFAULT_TFS = ALL_TFS
DEFAULT_SETUP_TFS = ["H1", "M15"]


def _fx(symbol, quote, jpy=False, spread=None):
    pip = 0.01 if jpy else 0.0001
    return dict(symbol=symbol, display_name=symbol, asset_class="fx", contract_size=100_000,
                tick_size=pip / 10, pip_size=pip, quote_currency=quote, min_lot=0.01, lot_step=0.01,
                max_lot=50, typical_spread=spread if spread is not None else pip * 1.2,
                provider_symbols={"oanda": f"{symbol[:3]}_{symbol[3:]}",
                                  "twelvedata": f"{symbol[:3]}/{symbol[3:]}",
                                  "forexcom": f"{symbol[:3]}/{symbol[3:]}",
                                  "tv_oanda": f"OANDA:{symbol}", "tv_forexcom": f"FOREXCOM:{symbol}"})


DEFAULT_ASSETS: list[dict] = [
    dict(symbol="XAUUSD", display_name="الذهب XAUUSD", asset_class="metal", contract_size=100,
         tick_size=0.01, pip_size=0.1, quote_currency="USD", min_lot=0.01, lot_step=0.01, max_lot=50,
         typical_spread=0.35, priority=10,
         provider_symbols={"oanda": "XAU_USD", "twelvedata": "XAU/USD", "forexcom": "Spot Gold",
                           "tv_oanda": "OANDA:XAUUSD", "tv_forexcom": "FOREXCOM:XAUUSD"}),
    dict(symbol="XAGUSD", display_name="الفضة XAGUSD", asset_class="metal", contract_size=5000,
         tick_size=0.001, pip_size=0.01, quote_currency="USD", min_lot=0.01, lot_step=0.01, max_lot=50,
         typical_spread=0.03, priority=5,
         provider_symbols={"oanda": "XAG_USD", "twelvedata": "XAG/USD", "forexcom": "Spot Silver",
                           "tv_oanda": "OANDA:XAGUSD", "tv_forexcom": "FOREXCOM:XAGUSD"}),
    {**_fx("EURUSD", "USD"), "priority": 8},
    {**_fx("GBPUSD", "USD"), "priority": 7},
    {**_fx("USDJPY", "JPY", jpy=True), "priority": 7},
    {**_fx("GBPJPY", "JPY", jpy=True, spread=0.03), "priority": 5},
    {**_fx("AUDUSD", "USD"), "priority": 4},
    {**_fx("USDCAD", "CAD"), "priority": 4},
    dict(symbol="NAS100", display_name="ناسداك NAS100", asset_class="index", contract_size=1,
         tick_size=0.1, pip_size=1.0, quote_currency="USD", min_lot=0.1, lot_step=0.1, max_lot=500,
         typical_spread=1.5, priority=6,
         provider_symbols={"oanda": "NAS100_USD", "twelvedata": None, "forexcom": "US Tech 100",
                           "tv_oanda": "OANDA:NAS100USD", "tv_forexcom": "FOREXCOM:NSXUSD"}),
    dict(symbol="US500", display_name="S&P 500 US500", asset_class="index", contract_size=1,
         tick_size=0.1, pip_size=1.0, quote_currency="USD", min_lot=0.1, lot_step=0.1, max_lot=500,
         typical_spread=0.5, priority=5,
         provider_symbols={"oanda": "SPX500_USD", "twelvedata": None, "forexcom": "US SP 500",
                           "tv_oanda": "OANDA:SPX500USD", "tv_forexcom": "FOREXCOM:SPXUSD"}),
    dict(symbol="BTCUSD", display_name="بيتكوين BTCUSD", asset_class="crypto", contract_size=1,
         tick_size=0.01, pip_size=1.0, quote_currency="USD", min_lot=0.01, lot_step=0.01, max_lot=10,
         typical_spread=30.0, priority=4,
         provider_symbols={"oanda": "BTC_USD", "twelvedata": "BTC/USD", "forexcom": "Bitcoin",
                           "tv_oanda": "BITSTAMP:BTCUSD", "tv_forexcom": "BITSTAMP:BTCUSD"}),
]

# FX pairs needed for converting P&L into the account currency (fetched as quotes only)
CONVERSION_PAIRS = ["USDJPY", "USDCAD", "GBPUSD", "EURUSD", "AUDUSD", "USDCHF", "NZDUSD"]
