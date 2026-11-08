# TRADER INTELLIGENCE

Market-analysis platform: an Android app plus an analysis server you run on your own machine.

> **Analysis and recommendations only.** No orders are ever sent. Scores are internal ratings, not probabilities of profit.

## Highlights
- **Honest track record:** results in R and money **after** spread and commission; a "win" means the final result of the trade is positive, not that TP1 was touched.
- **Immutable history:** entry, stop and targets are frozen when a signal is issued.
- **No fake data:** an asset without a configured feed is reported as such; stale data is flagged and never used to issue trades.
- **Rule-based engine:** multi-timeframe structure (BOS/CHoCH), liquidity pools and sweeps, order blocks and FVGs, EMA/RSI/MACD/ATR/VWAP, previous day/week ranges, Fibonacci, news blackout. A 100-point score (A+/A/B/C) with a full explanation. Lower-timeframe confirmation is required for CONFIRMED status.

## Layout
`backend/` FastAPI + pure-Python engine · `android/` Kotlin, Compose, Material 3, MVVM/Clean, Room, Retrofit, WorkManager · `docs/` · `.github/workflows/ci.yml` (tests + APK build).

## Quick start
1. `cp .env.example .env` and fill in at least `OANDA_API_TOKEN` and `APP_API_TOKEN`.
2. `./start_backend.sh` (or `start_backend.bat` on Windows, or `docker compose up -d`). API docs: `http://localhost:8000/docs`.
3. Install the APK from the CI artifacts, open **Settings**, enter `http://<laptop-ip>:8000` and the app token.

See `docs/` for architecture, API, data sources and database schema.
