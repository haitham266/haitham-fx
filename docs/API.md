# REST API

Interactive OpenAPI documentation is served by the backend at `http://<server>:8000/docs`.
All routes except `/api/health` require the header `X-API-Key: <APP_API_TOKEN>`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | server time, provider health, scheduler status |
| GET | `/api/dashboard` | market status, today's counts, strongest signal, 30-day performance, biases |
| GET | `/api/opportunities?symbol&direction&grade&timeframe&status&days` | signals sorted by score |
| GET | `/api/opportunities/{id}` | full card + event log |
| GET | `/api/history?symbol&days` | issued signals (excluding watch-only) |
| GET | `/api/performance?days&symbol&asset_class` | stats in R and money after costs, by grade |
| GET | `/api/analysis`, `/api/analysis/{symbol}` | latest multi-timeframe analysis |
| GET | `/api/candles/{symbol}?tf&limit` | completed candles from the analysis feed |
| GET | `/api/news?days&impact&currency` | economic calendar with affected assets |
| GET/PUT/DELETE | `/api/assets` | watch-list, provider symbols, contract specs |
| GET/PATCH | `/api/settings` | risk, scan, news blackout, report, notifications, management |
| POST | `/api/risk/calc` | lot size, real risk, limit and correlation warnings |
| GET/POST | `/api/journal`, `/api/journal/{id}/close` | trades you actually took |
| GET | `/api/reports/latest` · POST `/api/reports/generate` | daily Arabic report |
| POST | `/api/scan?symbol` | run a scan now |
| GET | `/api/notifications?after_id` | notification feed (de-duplicated) |
| POST | `/api/devices` | register an FCM token (optional) |
