# Database

PostgreSQL (`DATABASE_URL`) or a SQLite file (`DATABASE_PATH`, default `backend/data/trader.db`), created automatically from
[`schema_pg.sql`](../backend/app/db/schema_pg.sql) / [`schema.sql`](../backend/app/db/schema.sql).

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

## Engines

* `DATABASE_URL=postgresql://...` selects **PostgreSQL** (production; survives restarts and redeploys).
  Tables are created if missing on startup from `schema_pg.sql`; existing data is never altered.
* `DATABASE_PATH=data/trader.db` keeps **SQLite** for local development. `DATABASE_URL` wins if both are set.
* `db/database.py` is the one storage interface (`q`, `one`, `run`, `insert_id`, `tx`); SQL in
  `db/repo.py` and `services/` is portable (`?` placeholders, `ON CONFLICT`, `RETURNING id`, JSON
  documents merged in Python). A test keeps `schema.sql` and `schema_pg.sql` in step.
* `system_markers` holds durable one-shot flags (`admin_bootstrap_consumed`, `sqlite_migration`).

## Migrating an existing SQLite database to PostgreSQL (operator command, never automatic)

    cd backend
    export DATABASE_URL='postgresql://...'                 # the EMPTY target database
    python -m app.cli migrate-sqlite-to-postgres --sqlite-path /path/to/trader.db --dry-run
    python -m app.cli migrate-sqlite-to-postgres --sqlite-path /path/to/trader.db

It snapshots the SQLite file (online backup, safe while the old server runs), then in ONE
transaction creates the schema, copies every table with ids, foreign keys, password hashes and
token hashes unchanged, resets ID sequences, verifies row counts and every row, writes the
`sqlite_migration` marker, and commits. Any error or mismatch rolls everything back. It aborts
if the target has any rows (it never overwrites) so run it before the new backend first starts
against that database (the app seeds default assets on first start).

## Tests

    pytest                                            # SQLite
    TEST_DATABASE_URL=postgresql://... pytest          # real PostgreSQL (one throw-away schema per test)
