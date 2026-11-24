"""One-off SQLite -> PostgreSQL data migration. Operator command only; the app never runs it.

Guarantees (all enforced here, covered by tests):
* The source is read from a consistent snapshot (sqlite3 online-backup API into a private temp
  file), so a running server can keep writing to the live file.
* The target must be EMPTY: any row in any table (including a previous migration marker)
  aborts the run before anything is written. Nothing is ever overwritten or deleted.
* Everything happens in ONE PostgreSQL transaction (schema creation, row copy, sequence
  reset, verification, marker). Any error or mismatch rolls the whole thing back.
* Primary keys, foreign keys, password hashes, token hashes and settings are copied verbatim.
* Identity sequences are reset past the highest copied id.
* Verification before commit: per-table row counts AND a full row-by-row read-back comparison.
* A ``sqlite_migration`` row in ``system_markers`` records the migration.
"""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .database import SCHEMA_VERSION, _PG_SCHEMA, iso, is_postgres_url, utcnow

MIGRATION_MARKER = "sqlite_migration"

# Parents before children (foreign keys). schema_version is created by the target itself.
TABLES: list[tuple[str, str]] = [
    ("assets", "symbol"), ("signals", "id"), ("signal_events", "id"), ("notifications", "id"),
    ("economic_events", "id"), ("analyses", "symbol"), ("reports", "id"), ("provider_health", "provider"),
    ("settings", "key"), ("iron_channel_events", "id"), ("devices", "token"), ("journal", "id"), ("macro_cache", "key"),
    ("users", "id"), ("auth_tokens", "token_hash"), ("app_release", "id"), ("ai_reviews", "setup_key"),
    ("ai_briefs", "id"), ("password_resets", "email"), ("password_reset_limits", "key"),
    ("system_markers", "name"),
]
IDENTITY_TABLES = ["signals", "signal_events", "notifications", "economic_events", "reports",
                   "journal", "users", "ai_briefs", "iron_channel_events"]


class MigrationError(Exception):
    pass


@dataclass
class Report:
    counts: dict[str, int] = field(default_factory=dict)
    committed: bool = False
    dry_run: bool = False

    def lines(self) -> list[str]:
        out = [f"  {t:24s} {n:>8d}" for t, n in self.counts.items()]
        out.append("  total rows copied: %d" % sum(self.counts.values()))
        return out


def snapshot_sqlite(path: str) -> tuple[sqlite3.Connection, str]:
    """Consistent read-only copy of a live SQLite file (online backup). Returns (conn, temp_dir)."""
    if not os.path.isfile(path):
        raise MigrationError(f"SQLite file not found: {path}")
    src = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
    tmpdir = tempfile.mkdtemp(prefix="ti-migrate-")
    dst_path = os.path.join(tmpdir, "snapshot.db")
    dst = sqlite3.connect(dst_path)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    snap = sqlite3.connect(dst_path)
    snap.row_factory = sqlite3.Row
    return snap, tmpdir


def _columns_sqlite(snap, table: str) -> list[str]:
    return [r["name"] for r in snap.execute(f"PRAGMA table_info({table})")]


def _columns_pg(cur, table: str) -> list[str]:
    cur.execute("SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() "
                "AND table_name=%s ORDER BY ordinal_position", (table,))
    return [r["column_name"] for r in cur.fetchall()]


def migrate_sqlite_to_postgres(sqlite_path: str, database_url: str, *, dry_run: bool = False,
                               log=print) -> Report:
    if not is_postgres_url(database_url):
        raise MigrationError("DATABASE_URL must be a postgres:// or postgresql:// URL")
    import psycopg
    from psycopg.rows import dict_row

    snap, tmpdir = snapshot_sqlite(sqlite_path)
    report = Report(dry_run=dry_run)
    conn = None
    try:
        # Source sanity: only known tables, so nothing is silently dropped.
        src_tables = {r["name"] for r in snap.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        known = {t for t, _ in TABLES} | {"schema_version"}
        unknown = src_tables - known
        if unknown:
            raise MigrationError(f"source has tables this tool does not know: {sorted(unknown)}")

        conn = psycopg.connect(database_url, autocommit=True, row_factory=dict_row, connect_timeout=15,
                               prepare_threshold=None)
        conn.execute("BEGIN")
        try:
            cur = conn.cursor()
            cur.execute("SELECT pg_advisory_xact_lock(727002)")  # one migration at a time
            # 1. Target must be empty (checked inside the transaction, before any write).
            existing = cur.execute("SELECT table_name FROM information_schema.tables "
                                   "WHERE table_schema=current_schema()").fetchall()
            for r in existing:
                t = r["table_name"]
                if t not in {x for x, _ in TABLES} | {"schema_version"}:
                    raise MigrationError(f"target schema contains unexpected table '{t}'; refusing")
                if t == "schema_version":
                    continue
                n = cur.execute(f'SELECT count(*) AS n FROM "{t}"').fetchone()["n"]
                if n:
                    raise MigrationError(f"target is not empty: table '{t}' already has {n} row(s). "
                                         "Aborting without changing anything.")
            # 2. Create schema (same transaction) and compare column sets table by table.
            cur.execute(_PG_SCHEMA.read_text(encoding="utf-8"))
            if cur.execute("SELECT 1 FROM schema_version").fetchone() is None:
                cur.execute("INSERT INTO schema_version(version) VALUES (%s)", (SCHEMA_VERSION,))
            # 3. Copy.
            plan: dict[str, tuple[list[str], str]] = {}
            for table, pk in TABLES:
                if table not in src_tables:
                    report.counts[table] = 0
                    continue
                scols = _columns_sqlite(snap, table)
                pcols = _columns_pg(cur, table)
                if set(scols) != set(pcols):
                    raise MigrationError(f"column mismatch in '{table}': sqlite={sorted(scols)} postgres={sorted(pcols)}")
                plan[table] = (pcols, pk)
                rows = snap.execute(f"SELECT {','.join(pcols)} FROM {table} ORDER BY {pk}").fetchall()
                if rows:
                    ph = ",".join(["%s"] * len(pcols))
                    cur.executemany(f'INSERT INTO "{table}"({",".join(pcols)}) OVERRIDING SYSTEM VALUE VALUES ({ph})'
                                    if table in IDENTITY_TABLES else
                                    f'INSERT INTO "{table}"({",".join(pcols)}) VALUES ({ph})',
                                    [tuple(r[c] for c in pcols) for r in rows])
                report.counts[table] = len(rows)
            # 4. Reset identity sequences past the max copied id.
            for table in IDENTITY_TABLES:
                cur.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                            f"COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)")
            # 5. Verify: counts and every row, read back from Postgres.
            for table, (pcols, pk) in plan.items():
                n = cur.execute(f'SELECT count(*) AS n FROM "{table}"').fetchone()["n"]
                if n != report.counts[table]:
                    raise MigrationError(f"row count mismatch in '{table}': sqlite={report.counts[table]} postgres={n}")
                want = [tuple(r[c] for c in pcols) for r in snap.execute(
                    f"SELECT {','.join(pcols)} FROM {table} ORDER BY {pk}")]
                got = [tuple(r[c] for c in pcols) for r in cur.execute(
                    f'SELECT {",".join(pcols)} FROM "{table}" ORDER BY {pk}').fetchall()]
                if want != got:
                    raise MigrationError(f"content mismatch after copy in table '{table}'")
            for table in IDENTITY_TABLES:
                if table in plan:
                    seq = cur.execute(f"SELECT nextval(pg_get_serial_sequence('{table}','id')) AS v").fetchone()["v"]
                    mx = cur.execute(f"SELECT COALESCE(MAX(id),0) AS m FROM {table}").fetchone()["m"]
                    if seq <= mx:
                        raise MigrationError(f"sequence for '{table}' not past max id")
                    cur.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), %s, false)", (seq,))
            # 6. Marker, then commit (or roll back for a dry run).
            marker = {"source": os.path.basename(sqlite_path), "migrated_at": iso(utcnow()),
                      "row_counts": report.counts}
            cur.execute("INSERT INTO system_markers(name, value, created_at) VALUES (%s,%s,%s)",
                        (MIGRATION_MARKER, json.dumps(marker), iso(utcnow())))
            if dry_run:
                conn.execute("ROLLBACK")
                log("dry run complete: everything verified, rolled back (nothing was written)")
            else:
                conn.execute("COMMIT")
                report.committed = True
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise
        return report
    finally:
        if conn is not None:
            conn.close()
        snap.close()
        for f in Path(tmpdir).glob("*"):
            f.unlink(missing_ok=True)
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass
