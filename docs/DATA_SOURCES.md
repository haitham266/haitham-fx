# Data sources — what is official, what it costs, what it can't do

## OANDA v20 REST (default analysis feed)
- Free demo ("practice") account; personal token from *Manage API Access*. Host `api-fxpractice.oanda.com` (demo) or `api-fxtrade.oanda.com` (live).
- `GET /v3/instruments/{instrument}/candles?price=BAM` — bid, ask and mid OHLC, up to 5000 candles per request, M5…monthly. Daily candles are requested with `dailyAlignment=0&alignmentTimezone=UTC` and weekly with `weeklyAlignment=Monday`, matching the engine.
- Real spread is measured from bid/ask closes and used in signal tracking.
- Symbols: `XAU_USD, XAG_USD, EUR_USD, …, NAS100_USD, SPX500_USD`. `BTC_USD` availability depends on the account's region.

## FOREX.com — GAIN Capital / City Index API
- Requires username + password + **AppKey** issued by FOREX.com support (support.en@forex.com). Not every account type or region is granted access.
- Session `POST https://ciapi.cityindex.com/v2/Session`, then headers `UserName` and `Session`.
- Market lookup `GET /TradingAPI/cfd/markets?MarketName=…`, bars `GET /TradingAPI/market/{id}/barhistory?interval=…&span=…&PriceBars=…` (≈4000 max).
- Live bid/ask streaming (Lightstreamer) is not used in v1.
- The adapter is written against this contract and **must be validated with a real AppKey**. Trading endpoints are deliberately not implemented.

## Twelve Data (optional fallback)
- Free plan: 8 credits/minute and 800/day; forex, crypto, XAU/XAG. Index CFDs are not on the free plan (mapped to `None`).
- The adapter enforces the per-minute rate and a daily budget.

## TradingView
- There is **no public market-data API**. The app embeds the official free *Advanced Chart* widget for display, with the symbol chosen in Settings (`OANDA:XAUUSD` by default, or `FOREXCOM:XAUUSD`).
- Nothing is read out of the widget. Advanced Charts / Trading Platform libraries require a license application and your own datafeed; TradingView alert webhooks require a paid TradingView plan. Neither is needed for v1.
- Choosing the OANDA chart feed keeps chart prices identical to the analysis prices; FOREX.com prices can differ by a few cents or pips.

## Economic calendar
- Default: the public weekly JSON export of the Forex Factory calendar (`CALENDAR_URL`). The parser is isolated in `backend/app/providers/calendar.py`, so a licensed calendar API can replace it.

## Adding a provider
Implement `DataProvider` (`backend/app/providers/base.py`): `configured()`, `supports(tf)`, `candles(symbol, tf, count)` returning **completed** candles only, and register it in `registry.py`. Add its symbol key to each asset's `provider_symbols`. No other code changes are needed.
