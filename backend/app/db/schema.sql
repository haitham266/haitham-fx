-- TRADER INTELLIGENCE database schema (SQLite). Times are ISO-8601 UTC strings.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);

-- Watch-list and per-broker contract specification
CREATE TABLE IF NOT EXISTS assets (
    symbol            TEXT PRIMARY KEY,           -- canonical, e.g. XAUUSD
    display_name      TEXT NOT NULL,
    asset_class       TEXT NOT NULL,              -- fx | metal | index | crypto | energy
    enabled           INTEGER NOT NULL DEFAULT 1,
    favorite          INTEGER NOT NULL DEFAULT 0,
    priority          INTEGER NOT NULL DEFAULT 0, -- higher = analysed first
    timeframes        TEXT NOT NULL,              -- JSON list of analysis TFs, e.g. ["D1","H4","H1","M15"]
    setup_timeframes  TEXT NOT NULL,              -- JSON list of TFs that may produce trades
    provider_symbols  TEXT NOT NULL,              -- JSON {"twelvedata":"XAU/USD","forexcom":"..."}
    contract_size     REAL NOT NULL,
    tick_size         REAL NOT NULL,
    pip_size          REAL NOT NULL,
    quote_currency    TEXT NOT NULL,
    min_lot           REAL NOT NULL DEFAULT 0.01,
    lot_step          REAL NOT NULL DEFAULT 0.01,
    max_lot           REAL NOT NULL DEFAULT 100,
    commission_per_lot REAL NOT NULL DEFAULT 0,
    typical_spread    REAL NOT NULL DEFAULT 0,    -- price units, used when the feed has no bid/ask
    spec_verified     INTEGER NOT NULL DEFAULT 0, -- 1 once the user confirmed the broker spec
    created_at        TEXT NOT NULL
);

-- Every opportunity ever issued. Rows are immutable except status/outcome columns.
CREATE TABLE IF NOT EXISTS signals (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    setup_key       TEXT NOT NULL UNIQUE,         -- de-duplication key
    symbol          TEXT NOT NULL,
    direction       TEXT NOT NULL,
    timeframe       TEXT NOT NULL,
    status          TEXT NOT NULL,
    grade           TEXT NOT NULL,
    score           REAL NOT NULL,
    market_price    REAL NOT NULL,
    entry           REAL NOT NULL,
    stop_loss       REAL NOT NULL,
    tp1             REAL NOT NULL,
    tp2             REAL,
    tp3             REAL,
    payload         TEXT NOT NULL,                -- full JSON card (reasons, score breakdown...)
    issued_at       TEXT NOT NULL,
    expires_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    data_source     TEXT NOT NULL,
    -- tracking / outcome
    track_state     TEXT,                          -- JSON TrackState
    filled_at       TEXT,
    closed_at       TEXT,
    result_r        REAL,                          -- after spread/slippage/commission
    result_money    REAL,
    tps_hit         INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_signals_status ON signals(status);
CREATE INDEX IF NOT EXISTS ix_signals_symbol ON signals(symbol, issued_at);

CREATE TABLE IF NOT EXISTS signal_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_id   INTEGER NOT NULL REFERENCES signals(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,
    price       REAL,
    at          TEXT NOT NULL,
    UNIQUE (signal_id, kind)
);

-- Outgoing notifications; dedupe_key guarantees one notification per event.
-- provider_id/source_trade_key/event_type: additive provider-attribution envelope
-- (null on rows written before it existed). Existing databases get these columns
-- through the additive migration in database.py, not from this file.
CREATE TABLE IF NOT EXISTS notifications (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dedupe_key  TEXT NOT NULL UNIQUE,
    kind        TEXT NOT NULL,
    title       TEXT NOT NULL,
    body        TEXT NOT NULL,
    signal_id   INTEGER,
    created_at  TEXT NOT NULL,
    pushed      INTEGER NOT NULL DEFAULT 0,
    provider_id      TEXT,
    source_trade_key TEXT,
    event_type       TEXT
);

-- Iron Stops Telegram receiver: one durable row per consumed update from the single
-- allowlisted channel. update_id UNIQUE is the exactly-once guarantee; quarantined and
-- conflict rows wait for owner review, never guessed.
CREATE TABLE IF NOT EXISTS iron_channel_events (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    update_id         INTEGER NOT NULL UNIQUE,
    channel_id        INTEGER NOT NULL,
    message_id        INTEGER NOT NULL,
    kind              TEXT NOT NULL,           -- channel_post | edited_channel_post
    telegram_at       TEXT NOT NULL,           -- Telegram transport timestamp, UTC
    text_raw          TEXT,
    parse_status      TEXT NOT NULL,           -- applied | quarantined | conflict | ignored | duplicate
    event_type        TEXT,
    source_trade_key  TEXT,
    payload           TEXT,                    -- parsed event JSON
    quarantine_reason TEXT,
    notified          INTEGER NOT NULL DEFAULT 0,
    received_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_iron_channel_events_msg ON iron_channel_events(channel_id, message_id);

CREATE TABLE IF NOT EXISTS economic_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    event_time  TEXT NOT NULL,
    currency    TEXT NOT NULL,
    title       TEXT NOT NULL,
    impact      TEXT NOT NULL,
    actual      TEXT,
    forecast    TEXT,
    previous    TEXT,
    source      TEXT NOT NULL,
    UNIQUE (event_time, currency, title)
);

-- Latest per-asset analysis snapshot (for the daily analysis screen)
CREATE TABLE IF NOT EXISTS analyses (
    symbol      TEXT PRIMARY KEY,
    payload     TEXT NOT NULL,
    as_of       TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reports (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at   TEXT NOT NULL,
    kind         TEXT NOT NULL,                  -- daily | manual
    language     TEXT NOT NULL,
    generator    TEXT NOT NULL,                  -- template | claude
    content      TEXT NOT NULL,                  -- markdown
    data         TEXT NOT NULL,                  -- JSON facts the text was built from
    data_as_of   TEXT
);

CREATE TABLE IF NOT EXISTS provider_health (
    provider     TEXT PRIMARY KEY,
    ok           INTEGER NOT NULL,
    last_success TEXT,
    last_error   TEXT,
    last_error_at TEXT,
    calls_today  INTEGER NOT NULL DEFAULT 0,
    day          TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL                          -- JSON
);

CREATE TABLE IF NOT EXISTS devices (
    token      TEXT PRIMARY KEY,
    platform   TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Trades the user actually took (manual journal for the risk page)
CREATE TABLE IF NOT EXISTS journal (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_id   INTEGER REFERENCES signals(id),
    symbol      TEXT NOT NULL,
    direction   TEXT NOT NULL,
    lots        REAL NOT NULL,
    entry       REAL NOT NULL,
    stop_loss   REAL NOT NULL,
    risk_amount REAL NOT NULL,
    opened_at   TEXT NOT NULL,
    closed_at   TEXT,
    pnl         REAL,
    note        TEXT
);

-- Macro data cache (Alpha Vantage / FMP), one row per series
CREATE TABLE IF NOT EXISTS macro_cache (
    key        TEXT PRIMARY KEY,
    payload    TEXT,
    fetched_at TEXT,
    ok         INTEGER NOT NULL DEFAULT 1,
    error      TEXT
);

-- User accounts (email + password login) and their bearer session tokens
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT NOT NULL UNIQUE,          -- stored lowercase
    password_hash TEXT NOT NULL,                 -- scrypt$N$r$p$salt_hex$hash_hex
    role          TEXT NOT NULL DEFAULT 'user',  -- user | admin
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_tokens (
    token_hash TEXT PRIMARY KEY,                 -- sha256 of the bearer token (token itself never stored)
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_auth_tokens_user ON auth_tokens(user_id);

-- Latest published Android release; admin maintains it, the app polls it for in-app updates
CREATE TABLE IF NOT EXISTS app_release (
    id                  INTEGER PRIMARY KEY CHECK (id = 1),
    version_code        INTEGER NOT NULL,
    version_name        TEXT NOT NULL,
    apk_url             TEXT NOT NULL,
    sha256              TEXT NOT NULL,
    min_supported_code  INTEGER NOT NULL,
    updated_at          TEXT NOT NULL
);

-- AI analyst: one cached verdict per signal setup, and periodic per-symbol briefs
CREATE TABLE IF NOT EXISTS ai_reviews (
    setup_key  TEXT PRIMARY KEY,
    payload    TEXT NOT NULL,
    model      TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_briefs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol     TEXT NOT NULL,
    payload    TEXT NOT NULL,
    model      TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS password_resets (
    email TEXT PRIMARY KEY, code_hash TEXT NOT NULL, expires_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS password_reset_limits (
    key TEXT PRIMARY KEY, window_start TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 0
);

-- Durable one-shot flags: admin bootstrap consumption, SQLite->Postgres migration record
CREATE TABLE IF NOT EXISTS system_markers (
    name       TEXT PRIMARY KEY,
    value      TEXT,
    created_at TEXT NOT NULL
);
