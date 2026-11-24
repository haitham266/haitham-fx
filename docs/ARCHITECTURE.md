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
| `detector.py` | strategy dispatch, multi-timeframe bias, zone selection, entry/SL/TP, 100-point score, status |
| `trend_targets.py` | `trend_targets` strategy: ATR-smoothed bands over SMA(high/low, 10); trend flips on band crossovers; entry at signal close, stop at the opposite band, three targets at ATR multiples |
| `risk.py` | lot sizing per contract spec with currency conversion, daily limits, correlation |
| `tracker.py` | candle-by-candle lifecycle with spread/slippage/commission; outcome in R |
| `backtest.py` | walk-forward backtest on prefixes only + statistics |
| `freshness.py` | stale-data detection aware of the FX weekend close |

### Signal status
`WATCH` (idea only) → `PENDING` (valid, waiting) → `CONFIRMED` → `ACTIVE` (filled) → `CLOSED`. Side exits: `CANCELLED` (TP1 reached before fill / invalidated) and `EXPIRED`. What "CONFIRMED" means is defined by the issuing strategy: for `trend_targets` the band crossover printed on the last closed bar; for `smc_zones` a zone touch plus a lower-timeframe CHoCH/BOS after the touch.

### Strategies ("methods")
Signals come from pluggable named strategies registered in `detector.STRATEGY_REGISTRY`. `settings.strategy.enabled` picks which ones run (default: `trend_targets` only); `settings.strategy.display_names` holds the user-facing method names (`trend_targets` = "Haitham Target Trend"). Every opportunity carries a `strategy` key in its payload and in the API, and `/api/strategies` lists the methods for the app's method tabs. Adding a method = register a key, add a generator in `analyze_asset`, add its params to settings — no other rework.

### Trend-band fidelity
`backend/scripts/fidelity_check.py` is the acceptance harness: it compares the engine against an independent reference implementation bar by bar (signal bar, direction, entry, stop, all targets, hit flags, per-bar trend state — 100% required) and measures the ambiguous behaviors the concept leaves open: ATR smoothing method (Wilder RMA chosen, matching TradingView `ta.atr`), history depth (recursive ATR needs a 1000-bar fetch window for recent signals to match full-history behavior; `DEFAULT_BARS` is 1000), and hit timing (levels count from the bar after the signal). Run: `python3 scripts/fidelity_check.py`.

### Score (100)
Timeframe alignment 25 · market structure 20 · liquidity & location 20 · indicators 15 · news 10 · risk/reward 10. Grade: A+ ≥85, A ≥75, B ≥60, C <60. The score is the displayed signal strength. The `smc_zones` strategy additionally gates issues below `min_score_actionable` or below the minimum R:R at TP2; `trend_targets` treats its own crossover as the confirmation and does not gate on score.

### Outcome accounting
Default management: close 50% at TP1, 30% at TP2, 20% at TP3; move the stop to entry after TP1 (configurable). If the stop and a target fall inside the same candle, the **stop is assumed first**. Buy fills need the ask (bid + spread) to reach entry.

## Android (android/app)
Clean layering: `ui` (Compose screens + ViewModels) → `domain` (`TraderRepository` interface, `Load` state) → `data` (Retrofit API, Room cache, DataStore prefs). Manual DI in `AppContainer`. Every screen shows when it is displaying cached data and when the prices were last updated.

## Security
- Broker keys exist only in the server's `.env` (git-ignored). The app stores only the server URL and the app token.
- Accounts are email+password (scrypt hashes, bearer session tokens; only token hashes are stored). Two credentials authenticate requests: a session bearer token, or the legacy shared `X-API-Key` (treated as admin). All API routes except `/api/health` and `/api/app/version` require one of them.
- Self-registration is open and **always** yields `role=user`. The admin role is granted only by a server operator, two ways: the offline CLI `cd backend && python -m app.cli make-admin user@example.com` (see `app/cli.py`, for hosts with shell access), and a one-time launch bootstrap `POST /api/auth/bootstrap-admin` gated by the `ADMIN_BOOTSTRAP_TOKEN` env var (for hosts without shell access, e.g. Render; unset the var right after bootstrap). Registration itself can never elevate — nobody can claim admin by registering an address first, and the bootstrap route only ever promotes the authenticated caller. A promotion applies immediately, including to already-issued session tokens.
- No trading endpoint exists in the backend or the app. Future execution must be a separate, explicitly approved feature with per-order manual confirmation.
