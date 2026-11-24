# REST API

Interactive OpenAPI documentation is served by the backend at `http://<server>:8000/docs`.
Every route except `/api/health` and `/api/app/version` requires either a session bearer
token (from `/api/auth/register` or `/api/auth/login`) or the legacy shared header
`X-API-Key: <APP_API_TOKEN>` (treated as admin).

## Accounts

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/register` | create an account; always returns `role=user` — registration never grants admin |
| POST | `/api/auth/login` | exchange email+password for a bearer session token |
| GET | `/api/auth/me` | current identity (`id`, `email`, `role`, `created_at`) |
| POST | `/api/auth/logout` | revoke the current bearer token |
| POST | `/api/auth/bootstrap-admin` | one-time launch bootstrap: `{"bootstrap_token": "..."}` promotes the calling user to admin when it matches the server env `ADMIN_BOOTSTRAP_TOKEN`; 403 on mismatch, 404 when the env is unset (disabled). Only ever promotes the caller. **Single use:** a durable database marker is consumed in the same transaction as the promotion; every later call returns 410 even while the env token is still set |
| GET | `/api/app/version` | public: latest Android release metadata (for in-app update checks) |
| PUT | `/api/app/version` | admin only: publish Android release metadata |

**Admin role.** Registration never elevates; admin is granted two ways, both operator-only:
1. operator CLI, directly against the database named by `DATABASE_URL` (or `DATABASE_PATH`);
   no user password, no HTTP: `cd backend && python -m app.cli make-admin user@example.com`
   (the email must already be registered). There is no email-based auto-promotion;
2. one-time launch bootstrap: set `ADMIN_BOOTSTRAP_TOKEN`, call `POST /api/auth/bootstrap-admin`
   from the registered account. It works once, then the marker rejects every later use.
   Unset the env var afterwards anyway.

## Market data & signals

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | server time, provider health, scheduler status |
| GET | `/api/dashboard` | market status, today's counts, strongest signal, 30-day performance, biases |
| GET | `/api/strategies` | named signal strategies ("methods"): key, display name, enabled flag, params |
| GET | `/api/opportunities?symbol&direction&grade&timeframe&status&days` | signals sorted by score; each includes `strategy` (issuing method) and `targets_hit` (per-target booleans for UI checkmarks) |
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

## Password reset (HAITHAM FX)

POST /api/auth/forgot-password {email} always returns 202 and the same neutral message. A configured, verified Brevo sender sends an 8-digit code, expiring in 15 minutes. The database stores only a salted-by-email hash. Requests are capped at 3/email/hour and 10/IP/hour. POST /api/auth/reset-password {email,code,new_password} consumes a valid code once, changes the password and revokes existing sessions. Five incorrect attempts invalidate that code. BREVO_API_KEY and RESET_SENDER_EMAIL must be configured server-side. No delivery is claimed until sender approval and a real email test pass.
