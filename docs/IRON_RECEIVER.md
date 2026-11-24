# Iron Stops Telegram receiver (review branch)

Turns the owner's goldhotzone channel posts into Iron Stops trade records and notifications.

## What it does

- Polls Telegram `getUpdates` for exactly one allowlisted channel (`-1004308149617`). The
  webhook is never touched; if a webhook is ever set, `getUpdates` answers 409 and the
  receiver pauses itself instead of fighting it.
- Parses the EA's post templates (verified against the owner's channel screen recording,
  2026-11-24): entry posts (سعر الدخول / وقف الخسارة / الهدف) and generic profit closes
  (real message 840). Daily performance reports are recorded as `ignored`, not quarantined.
  Loss-close wording (بخسارة) is accepted per the owner's description but marked
  `wording_verified=false` until a real loss post arrives.
- Close reasons come ONLY from explicit words in the post: هدف/target → `CLOSE_TARGET`,
  ستوب/stop → `CLOSE_STOP`, يدوي/جزئي → `CLOSE_OTHER`, otherwise `CLOSE_UNKNOWN`. Nothing is
  inferred from price levels or points.
- Correlates closes to the open trade with the same recommendation number. A close with no
  open match, or a second open with a number already open (number-reset ambiguity), is
  quarantined for review — never guessed.
- Keeps the EA's text time raw/naive (timezone unconfirmed) and stores the Telegram transport
  timestamp (UTC) separately.
- Posts older than receiver enablement import SILENTLY (history reconciliation, no
  notification). New posts queue exactly one notification per event
  (`notifications.dedupe_key` UNIQUE + `iron_channel_events.update_id` UNIQUE).
- Edits that change an already-applied event are flagged `conflict`; the applied trade is
  never silently rewritten. Harmless edits are recorded as `duplicate`.

## Notification envelope (additive, agreed with the app side)

`notifications` rows and the FCM data payload carry, next to the existing
`id/dedupe_key/kind/title/body/signal_id/created_at`:

- `provider_id`: `haitham_iron_stops` | `trend_targets` | null (null = legacy pre-envelope row)
- `source_trade_key`: `goldhotzone:rec:<number>:<posted_open_local>` (Iron events; signal_id is always null)
- `event_type`: `OPEN` | `CLOSE_TARGET` | `CLOSE_STOP` | `CLOSE_OTHER` | `CLOSE_UNKNOWN` | null

Iron events use `kind="TRADE_EVENT"`; titles are prefixed via `trade_title` ("Haitham Iron Stops | ...").

## Configuration (env, off by default)

```
IRON_RECEIVER_ENABLED=0        # 1 enables polling; consumes channel updates - owner approval required
IRON_RECEIVER_BOT_TOKEN=       # BotFather token of the receiver bot (admin in the channel)
IRON_RECEIVER_POLL_SEC=25      # poll interval (scheduler floor is 30s)
```

Delivery latency when enabled: receiver poll (~30s) + the existing FCM push batch (60s). True
instant push needs the app-side FCM work (token registration, event-triggered send).

## Schema

SCHEMA_VERSION 2. New table `iron_channel_events` (durable per-update record) and three
nullable columns on `notifications`. Fresh databases get them from schema.sql/schema_pg.sql;
existing databases get the columns from idempotent additive ALTERs in `migrate()`. The
SQLite→PostgreSQL migration includes the new table.

## Admin endpoints

- `GET /api/strategy-providers/haitham_iron_stops/receiver/status` (admin): receiver state,
  pause/error info, and the quarantine/conflict review list.
- The Iron `current` payload's `automation_status` now reflects the real receiver state:
  `receiver_not_enabled` | `receiver_enabled` | `receiver_paused`.

## Production enablement steps (each needs explicit owner approval)

1. Deploy the review branch to the backend host (Render) with `IRON_RECEIVER_ENABLED=0`.
   Startup migration adds the columns/table; live data does not change.
2. Set `IRON_RECEIVER_BOT_TOKEN` (vault: "Haitham Iron Stops Telegram receiver bot token").
3. Enable the receiver (`IRON_RECEIVER_ENABLED=1`). First poll imports the pending message 840
   SILENTLY (it predates enablement): seeded rec 1 flips to CLOSED with the reported
   +2.7 points / $0.27, no notification, offset consumed.
4. New channel posts from then on produce notifications.
