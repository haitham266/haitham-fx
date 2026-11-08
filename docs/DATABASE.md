# Database

SQLite file (default `backend/data/trader.db`), created and migrated automatically from
[`backend/app/db/schema.sql`](../backend/app/db/schema.sql).

| Table | Content |
|---|---|
| `assets` | watch-list, per-provider symbols, timeframes, broker contract spec, `spec_verified` |
| `signals` | every issued idea; entry/SL/TP frozen; tracking state and outcome (R, money) |
| `signal_events` | FILLED, TP1…, STOP, CANCELLED… — unique per signal and kind |
| `notifications` | outgoing messages with a unique `dedupe_key` |
| `economic_events` | calendar |
| `analyses` | latest analysis snapshot per asset |
| `reports` | generated reports + the exact facts used |
| `provider_health` | last success/error per data source |
| `settings` | user settings (JSON per section) |
| `journal` | trades the user actually opened |
| `devices` | FCM tokens (optional push) |

SQLite was chosen over PostgreSQL because the server runs on a single laptop: no extra database
service to install. The repository layer (`db/repo.py`) is the only place with SQL.
