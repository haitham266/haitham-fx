# Iron Stops backend wiring, branch review only

No deployment, release, remote DB access or schema migration performed.

## Implemented
- Authenticated direct JSON GET `/api/strategy-providers/haitham_iron_stops/current`, plus harmless short alias.
- Optional strategy metadata endpoint.
- Scanner invokes the strategy independently of first-method scores, isolates errors.
- Atomic slot dedup and signal + notification enqueue in one transaction, using existing settings key/value storage and signals/notifications tables. No schema additions.
- One target stored with tp2/tp3 NULL. No invented confidence score. Legacy DB requires grade/score, populated zero/C internally, not exposed on this strategy's card.
- New signal queues existing NEW_SIGNAL notification path, honoring notification preference; default BUY explicit. FCM sending depends on existing Firebase configuration; polling notifications remain supported. No new Firebase credentials or promises of delivery.
- Single-target tracking uses 100% exit at target, no first-method partials or breakeven. Market-entry signals are tracked as ACTIVE recommendations, not actual broker executions.
- UI prices frozen per slot; target-hit flag reads later tracker state.

## Hard blocker: cannot emit live from current feed
`MarketDataService.iron_stops_snapshot` fails closed by design. No current configured provider establishes the required entire contract:
- Current executable bid/ask with source timestamp. TwelveData /price returns only price; do not manufacture spread.
- True current M30 open, not last closed M30 close. Current shared adapters intentionally drop forming bars.
- Broker-server calendar date and offset. Do not substitute Yemen timezone or UTC.
- Validated closed-M15 MT5 MACD/SAR buffers. MACD is EMA12-EMA26 and SMA9 signal. No unverified SAR seed implementation included.

A future single-source context adapter or user-authorized MT5 bridge must provide a typed Snapshot. Do not patch in midpoint, mixed feeds or guessed clock simply to make the screen show a trade.

Thus deploying this branch removes the missing route but returns `data_unavailable`, with null signal. It does NOT complete live EA equivalence. No extra paid market-data calls are made. No new live signal notification can occur while capability is absent.

Remaining differences: account/news/lot/position gates excluded, invalid levels safely rejected, broker string-truncation of prices not reproduced. Existing signal tracker uses OHLC after issue and stop-first collision policy, not tick-level EA exits. First partial candle may be omitted. Results must not be called actual EA performance. Daily clock nearest-quarter quirk retained; no historical backfill. EA source and embedded historical table are not copied.

Tests use isolated SQLite and synthetic quotes/buffers only. PostgreSQL transaction SQL uses existing portability abstraction but was not tested against a live PostgreSQL instance. No production secrets/database URL used.

Performance separation: `/api/performance?strategy=haitham_iron_stops` scopes results to the new method. Default performance excludes Iron Stops so the first method's stats do not silently change. No production data has been reclassified. Existing combined history/opportunities retain strategy tags.
