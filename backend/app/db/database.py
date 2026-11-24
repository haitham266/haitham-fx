"""Storage layer: one interface, two engines.

* ``DATABASE_URL`` (postgres:// or postgresql://) selects PostgreSQL. Use it in production:
  data survives restarts and redeploys of the web host.
* ``DATABASE_PATH`` selects a local SQLite file (local development, tests).

Both engines expose the same small interface (``q`` / ``one`` / ``run`` / ``insert_id`` /
``tx``) and take SQL written with ``?`` placeholders; the PostgreSQL engine rewrites them to
``%s``. Application SQL therefore sticks to the portable subset: ``ON CONFLICT`` upserts,
``RETURNING id`` for generated ids, and no engine-specific JSON functions (JSON columns are
TEXT and are merged in Python).

Thread-safety: one connection per Database guarded by a lock; the app's write volume is tiny.
The PostgreSQL engine reconnects once when the server dropped an idle connection (Neon
suspends idle compute and closes connections).
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = 2

# Columns added after SCHEMA_VERSION 1. migrate() creates fresh databases with the full schema
# and upgrades existing ones with these idempotent ALTERs (migrate never drops or rewrites data).
_ADDITIVE_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "notifications": [("provider_id", "TEXT"), ("source_trade_key", "TEXT"), ("event_type", "TEXT")],
}
# PostgreSQL columns created too narrow that must be widened in place (SQLite INTEGER is 64-bit
# already, so this applies to PG only). Widening never rewrites values and is lossless.
_WIDEN_COLUMNS_PG: dict[str, list[str]] = {
    "iron_channel_events": ["update_id", "channel_id", "message_id"],
}
_SQLITE_SCHEMA = Path(__file__).with_name("schema.sql")
_PG_SCHEMA = Path(__file__).with_name("schema_pg.sql")
_PG_SCHEMES = ("postgres://", "postgresql://")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def parse_iso(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def is_postgres_url(value: str | None) -> bool:
    return bool(value) and value.strip().lower().startswith(_PG_SCHEMES)


_QUOTED = re.compile(r"('(?:[^']|'')*')")


def to_pyformat(sql: str) -> str:
    """``?`` placeholders -> ``%s`` (outside string literals); literal ``%`` is escaped."""
    parts = _QUOTED.split(sql)
    for i in range(0, len(parts), 2):  # even parts are outside quotes
        parts[i] = parts[i].replace("%", "%%").replace("?", "%s")
    for i in range(1, len(parts), 2):
        parts[i] = parts[i].replace("%", "%%")
    return "".join(parts)


class _Tx:
    """Handle yielded by ``Database.tx()``: ``execute`` returns a cursor (``fetchone``/``fetchall``)."""

    def __init__(self, db: "_BaseDB"):
        self._db = db

    def execute(self, sql: str, params: tuple | dict | list = ()):
        return self._db._execute(sql, params)


class _BaseDB:
    dialect = "base"
    for_update = ""          # row-lock suffix for read-modify-write SELECTs inside tx()

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._in_tx = False

    # -- engine hooks
    def _execute(self, sql: str, params=()):  # pragma: no cover - abstract
        raise NotImplementedError

    def _begin(self) -> None:  # pragma: no cover
        raise NotImplementedError

    def close(self) -> None:  # pragma: no cover
        raise NotImplementedError

    def migrate(self) -> None:  # pragma: no cover
        raise NotImplementedError

    # -- public interface
    @contextmanager
    def tx(self) -> Iterator[_Tx]:
        with self._lock:
            self._begin()
            self._in_tx = True
            try:
                yield _Tx(self)
                self._execute("COMMIT")
            except BaseException:
                try:
                    self._execute("ROLLBACK")
                except Exception:  # connection already gone: the server rolled back
                    pass
                raise
            finally:
                self._in_tx = False

    def q(self, sql: str, params: tuple | dict | list = ()) -> list[Any]:
        with self._lock:
            return self._execute(sql, params).fetchall()

    def one(self, sql: str, params: tuple | dict | list = ()) -> Any | None:
        with self._lock:
            return self._execute(sql, params).fetchone()

    def run(self, sql: str, params: tuple | dict | list = ()):
        """Execute a statement; the returned cursor exposes ``rowcount``."""
        with self._lock:
            return self._execute(sql, params)

    def insert_id(self, sql: str, params: tuple | dict | list = (), id_column: str = "id") -> int | None:
        """INSERT and return the generated id; None when ``ON CONFLICT DO NOTHING`` skipped the row."""
        with self._lock:
            row = self._execute(f"{sql.rstrip().rstrip(';')} RETURNING {id_column}", params).fetchone()
        return row[id_column] if row else None


class Database(_BaseDB):
    """SQLite engine (stdlib only). One file, no separate server: suitable for a laptop."""
    dialect = "sqlite"

    def __init__(self, path: str):
        super().__init__()
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL") if path != ":memory:" else None
        self._conn.execute("PRAGMA foreign_keys=ON")
        self.migrate()

    def migrate(self) -> None:
        with self._lock:
            self._conn.executescript(_SQLITE_SCHEMA.read_text(encoding="utf-8"))
            for table, cols in _ADDITIVE_COLUMNS.items():
                have = {r[1] for r in self._conn.execute(f"PRAGMA table_info({table})")}
                for name, coltype in cols:
                    if name not in have:
                        self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {coltype}")
            row = self._conn.execute("SELECT version FROM schema_version").fetchone()
            if row is None:
                self._conn.execute("INSERT INTO schema_version(version) VALUES (?)", (SCHEMA_VERSION,))

    def _begin(self) -> None:
        self._conn.execute("BEGIN")

    def _execute(self, sql: str, params=()):
        return self._conn.execute(sql, params)

    def close(self) -> None:
        self._conn.close()


class PostgresDatabase(_BaseDB):
    """PostgreSQL engine (psycopg 3), autocommit connection; ``tx()`` issues explicit BEGIN/COMMIT."""
    dialect = "postgres"
    for_update = " FOR UPDATE"

    def __init__(self, url: str, *, migrate: bool = True):
        super().__init__()
        import psycopg  # imported lazily: SQLite-only installs do not need the driver
        self._psycopg = psycopg
        self._url = url
        self._conn = None
        self._connect()
        if migrate:
            self.migrate()

    def _connect(self) -> None:
        from psycopg.rows import dict_row
        self._conn = self._psycopg.connect(
            self._url, autocommit=True, row_factory=dict_row, connect_timeout=15,
            prepare_threshold=None,  # no server-side prepared statements: safe behind poolers
            keepalives=1, keepalives_idle=30, keepalives_interval=10, keepalives_count=3)

    def _reconnect(self) -> None:
        try:
            if self._conn is not None:
                self._conn.close()
        except Exception:
            pass
        self._connect()

    def _is_dead(self, exc: Exception) -> bool:
        p = self._psycopg
        return isinstance(exc, (p.OperationalError, p.InterfaceError)) or self._conn is None or self._conn.closed

    def _execute(self, sql: str, params=()):
        stmt = to_pyformat(sql) if params else sql
        args = params or None
        try:
            return self._conn.execute(stmt, args)
        except Exception as exc:
            # Retry exactly once, and only outside a transaction (inside one the server state is lost).
            if self._in_tx or not self._is_dead(exc):
                raise
            self._reconnect()
            return self._conn.execute(stmt, args)

    def _begin(self) -> None:
        try:
            self._conn.execute("BEGIN")
        except Exception as exc:
            if not self._is_dead(exc):
                raise
            self._reconnect()
            self._conn.execute("BEGIN")

    def migrate(self) -> None:
        """Create missing tables/columns (idempotent). Never alters or drops existing data."""
        sql = _PG_SCHEMA.read_text(encoding="utf-8")
        with self.tx() as t:
            t.execute("SELECT pg_advisory_xact_lock(727001)")  # serialise concurrent boots
            self._conn.execute(sql)
            for table, cols in _ADDITIVE_COLUMNS.items():
                for name, coltype in cols:
                    t.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {coltype}")
            for table, cols in _WIDEN_COLUMNS_PG.items():
                for name in cols:
                    row = t.execute(
                        "SELECT data_type FROM information_schema.columns "
                        "WHERE table_schema=current_schema() AND table_name=? AND column_name=?",
                        (table, name)).fetchone()
                    if row and row["data_type"] == "integer":
                        t.execute(f"ALTER TABLE {table} ALTER COLUMN {name} TYPE BIGINT")
            if t.execute("SELECT 1 FROM schema_version").fetchone() is None:
                t.execute("INSERT INTO schema_version(version) VALUES (?)", (SCHEMA_VERSION,))

    def close(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.close()


def open_database(settings) -> _BaseDB:
    """DATABASE_URL (PostgreSQL) wins over DATABASE_PATH (SQLite)."""
    url = getattr(settings, "database_url", None)
    if url:
        if not is_postgres_url(url):
            raise ValueError("DATABASE_URL must start with postgres:// or postgresql://")
        return PostgresDatabase(url)
    return Database(settings.database_path)


def row_to_dict(row: Any | None, json_fields: tuple[str, ...] = ()) -> dict[str, Any] | None:
    if row is None:
        return None
    d = dict(row)
    for f in json_fields:
        if d.get(f) is not None:
            d[f] = json.loads(d[f])
    return d
