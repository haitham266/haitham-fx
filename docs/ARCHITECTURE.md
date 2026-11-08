# Architecture

```
 Android app (Kotlin, Compose)                     Backend on your laptop (FastAPI)
 ┌─────────────────────────────┐   HTTPS/HTTP +    ┌────────────────────────────────────────────┐
 │ UI (screens) ── ViewModels  │   X-API-Key       │ api/routes.py  (REST, OpenAPI at /docs)     │
 │        │                    │ ───────────────▶ │ scheduler.py   scan · track · calendar ·     │
 │ domain/TraderRepository     │                   │                push · daily report          │
 │        │                    │                   │ services/      scanner, signal_tracker,     │
 │ data/  Retrofit · Room cache│ ◀─── JSON ─────── │                market_data, reports,        │
 │        DataStore prefs      │                   │                notifier, performance        │
 │ work/  WorkManager notifs   │                   │ engine/        pure Python + numpy (tested) │
 │ TradingView widget (WebView)│                   │ providers/     OANDA · FOREX.com · Twelve   │
 └─────────────────────────────┘                   │ db/            SQLite (schema.sql)          │
                                                   └────────────────────────────────────────────┘
```

## Engine (backend/app/engine) — no I/O, fully unit-tested
| Module | Responsibility |
|---|---|
| `indicators.py` | EMA, Wilder RSI, MACD, ATR, session VWAP (skipped when volume is unavailable) |
| `structure.py` | fractal swings (known only k bars later), BOS / CHoCH, trend, premium/discount |
| `liquidity.py` | untaken swing highs/lows, equal highs/lows clusters (BSL/SSL), sweeps |
| `zones.py` | order blocks (origin of the impulse that broke structure), fair value gaps, confluence |
| `levels.py` | S/R clusters, Fibonacci, previous day/week high/low, look-ahead-safe resampling |
| `news.py` | instrument→currency mapping, impact inference, blackout window, fundamentals score |
| `detector.py` | multi-timeframe bias, zone selection, entry/SL/TP, 100-point score, status |
| `risk.py` | lot sizing per contract spec with currency conversion, daily limits, correlation |
| `tracker.py` | candle-by-candle lifecycle with spread/slippage/commission; outcome in R |
| `backtest.py` | walk-forward backtest on prefixes only + statistics |
| `freshness.py` | stale-data detection aware of the FX weekend close |

### Signal status
`WATCH` (idea only) → `PENDING` (valid zone, waiting for price) → `CONFIRMED` (zone touched **and** LTF CHoCH/BOS after the touch) → `ACTIVE` (filled) → `CLOSED`. Side exits: `CANCELLED` (TP1 reached before fill / invalidated) and `EXPIRED`.

### Score (100)
Timeframe alignment 25 · market structure 20 · liquidity & zones 20 · indicators 15 · news 10 · risk/reward 10. Grade: A+ ≥85, A ≥75, B ≥60, C <60. A trade is never issued below `min_score_actionable` or below the minimum R:R at TP2.

### Outcome accounting
Default management: close 50% at TP1, 30% at TP2, 20% at TP3; move the stop to entry after TP1 (configurable). If the stop and a target fall inside the same candle, the **stop is assumed first**. Buy fills need the ask (bid + spread) to reach entry.

## Android (android/app)
Clean layering: `ui` (Compose screens + ViewModels) → `domain` (`TraderRepository` interface, `Load` state) → `data` (Retrofit API, Room cache, DataStore prefs). Manual DI in `AppContainer`. Every screen shows when it is displaying cached data and when the prices were last updated.

## Security
- Broker keys exist only in the server's `.env` (git-ignored). The app stores only the server URL and the app token.
- All API routes except `/api/health` require `X-API-Key`.
- No trading endpoint exists in the backend or the app. Future execution must be a separate, explicitly approved feature with per-order manual confirmation.
