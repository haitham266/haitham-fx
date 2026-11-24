"""Test database factory. The same suite runs against both engines.

    pytest                                   -> SQLite (in memory / tmp files)
    TEST_DATABASE_URL=postgresql://... pytest -> a real PostgreSQL server; every test gets its own
                                                 throw-away schema (dropped when the session ends)
"""
from __future__ import annotations

import atexit
import os
import tempfile
import uuid
from urllib.parse import quote

from app.db.database import Database, PostgresDatabase

TEST_URL = os.environ.get("TEST_DATABASE_URL") or None
_schemas: list[str] = []


def using_postgres() -> bool:
    return TEST_URL is not None


def _admin():
    import psycopg
    return psycopg.connect(TEST_URL, autocommit=True)


def fresh_pg_url() -> str:
    """URL of a brand-new empty schema (search_path pinned) on the test server."""
    schema = "t_" + uuid.uuid4().hex[:12]
    with _admin() as c:
        c.execute(f"CREATE SCHEMA {schema}")
    _schemas.append(schema)
    sep = "&" if "?" in TEST_URL else "?"
    return f"{TEST_URL}{sep}options={quote('-c search_path=' + schema)}"


def new_db():
    """A fresh empty database on the engine under test."""
    return PostgresDatabase(fresh_pg_url()) if TEST_URL else Database(":memory:")


def new_target():
    """(db, env) where env tells the CLI/app which database this is (DATABASE_URL or DATABASE_PATH)."""
    if TEST_URL:
        url = fresh_pg_url()
        return PostgresDatabase(url), {"DATABASE_URL": url}
    path = os.path.join(tempfile.mkdtemp(prefix="ti-test-"), "trader.db")
    return Database(path), {"DATABASE_PATH": path}


def _cleanup():
    if TEST_URL and _schemas:
        try:
            with _admin() as c:
                for s in _schemas:
                    c.execute(f"DROP SCHEMA IF EXISTS {s} CASCADE")
        except Exception:
            pass


atexit.register(_cleanup)


def reopen(env):
    """A second connection to the database `new_target` created (simulates a process restart)."""
    return PostgresDatabase(env["DATABASE_URL"]) if "DATABASE_URL" in env else Database(env["DATABASE_PATH"])
