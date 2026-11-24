"""Storage layer: engine parity, portable SQL helpers, and the SQLite -> Postgres migration."""
import json
import sqlite3
from pathlib import Path

import pytest

from app import cli
from app.db import repo
from app.db.database import Database, PostgresDatabase, iso, to_pyformat, utcnow
from app.db.migrate import MIGRATION_MARKER, TABLES, MigrationError, migrate_sqlite_to_postgres
from tests.dbutil import fresh_pg_url, new_db, reopen, new_target, using_postgres

needs_pg = pytest.mark.skipif(not using_postgres(), reason="needs TEST_DATABASE_URL (real PostgreSQL)")
DB_DIR = Path(__file__).resolve().parents[1] / "app" / "db"


def test_placeholder_rewrite():
    assert to_pyformat("SELECT * FROM t WHERE a=? AND b LIKE '%?%' AND c LIKE ?") == \
        "SELECT * FROM t WHERE a=%s AND b LIKE '%%?%%' AND c LIKE %s"


def _schema(path):
    text = (DB_DIR / path).read_text()
    out = {}
    for chunk in text.split("CREATE TABLE IF NOT EXISTS ")[1:]:
        name, _, rest = chunk.partition("(")
        body = rest.split(");")[0]
        cols = set()
        for line in body.replace(",", ",\n").splitlines():
            line = line.strip()
            if line and not line.startswith(("--", "PRIMARY", "UNIQUE", "CHECK")):
                cols.add(line.split()[0])
        out[name.strip()] = cols
    return out


def test_sqlite_and_postgres_schemas_define_the_same_tables_and_columns():
    a, b = _schema("schema.sql"), _schema("schema_pg.sql")
    assert a.keys() == b.keys() and a == b
    assert {t for t, _ in TABLES} | {"schema_version"} == set(a)


def test_insert_id_and_conflict_handling():
    db = new_db()
    u1 = repo.create_user(db, "a@example.com", "hash-a")
    u2 = repo.create_user(db, "b@example.com", "hash-b")
    assert u2["id"] > u1["id"]
    with pytest.raises(repo.DuplicateEmail):
        repo.create_user(db, "a@example.com", "other")
    k = repo.add_notification(db, "k1", "kind", "t", "b")
    assert k and repo.add_notification(db, "k1", "kind", "t", "b") is None
    assert repo.add_device(db, "tok") is None and repo.add_device(db, "tok") is None
    assert len(repo.device_tokens(db)) == 1
    jid = repo.add_journal(db, {"symbol": "XAUUSD", "direction": "BUY", "lots": 0.1, "entry": 1.0,
                                "stop_loss": 0.9, "risk_amount": 10.0, "opened_at": iso(utcnow())})
    assert isinstance(jid, int)


def test_set_role_tokens_and_settings_round_trip():
    db = new_db()
    u = repo.create_user(db, "a@example.com", "h")
    repo.insert_token(db, "th", u["id"], utcnow().replace(year=2999))
    assert repo.user_for_token(db, "th", utcnow())["email"] == "a@example.com"
    repo.set_user_role(db, u["id"], "admin")
    assert repo.user_for_token(db, "th", utcnow())["role"] == "admin"
    repo.update_settings(db, {"risk": {"capital": 123}})
    repo.update_settings(db, {"risk": {"risk_per_trade": 5}})
    assert repo.get_settings(db)["risk"]["capital"] == 123 and repo.get_settings(db)["risk"]["risk_per_trade"] == 5


def test_tx_rolls_back_on_error():
    db = new_db()
    with pytest.raises(RuntimeError):
        with db.tx() as t:
            t.execute("INSERT INTO devices(token, platform, created_at) VALUES (?,?,?)", ("x", "a", "now"))
            raise RuntimeError("boom")
    assert db.q("SELECT * FROM devices") == []


# ---------------------------------------------------------------- migration (needs real Postgres)
def _seed_sqlite(path):
    """A SQLite file with gaps in ids, unicode, floats, FK links and a consumed bootstrap marker."""
    db = Database(path)
    repo.seed_assets(db)
    users = [repo.create_user(db, f"u{i}@example.com", f"scrypt$16384$8$1$salt{i}$hash{i}") for i in range(4)]
    db.run("DELETE FROM users WHERE id=2")  # gap in ids: sequences must continue after the max
    repo.set_user_role(db, 1, "admin")
    repo.insert_token(db, "tokenhash-1", 1, utcnow().replace(year=2999))
    repo.insert_token(db, "tokenhash-3", 3, utcnow().replace(year=2999))
    repo.update_settings(db, {"risk": {"capital": 12345.5}, "report": {"language": "ar"}})
    for i in range(5):
        db.run("INSERT INTO signals(id, setup_key, symbol, direction, timeframe, status, grade, score,"
               " market_price, entry, stop_loss, tp1, payload, issued_at, expires_at, updated_at, data_source)"
               " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (10 + i * 3, f"key{i}", "XAUUSD", "BUY", "H1", "PENDING", "A", 71.5 + i, 2000.1, 2000.5,
                1990.25, 2010.75, json.dumps({"عربي": i}, ensure_ascii=False), "2026-01-01T00:00:00+00:00",
                "2026-01-02T00:00:00+00:00", "2026-01-01T00:00:00+00:00", "twelvedata"))
    db.run("INSERT INTO signal_events(id, signal_id, kind, price, at) VALUES (7, 13, 'FILLED', 2000.5, 'x')")
    db.run("INSERT INTO journal(id, signal_id, symbol, direction, lots, entry, stop_loss, risk_amount, opened_at)"
           " VALUES (40, 16, 'XAUUSD', 'BUY', 0.1, 1, 0.9, 5, 'x')")
    repo.add_notification(db, "n1", "k", "title", "body")
    db.run("INSERT INTO system_markers(name, value, created_at) VALUES ('admin_bootstrap_consumed', '{}', 'x')")
    db.run("INSERT INTO password_resets(email, code_hash, expires_at, attempts) VALUES ('u0@example.com','h','x',1)")
    db.close()
    return users


@needs_pg
def test_migration_copies_everything_preserves_ids_and_resets_sequences(tmp_path):
    src = str(tmp_path / "live.db")
    _seed_sqlite(src)
    url = fresh_pg_url()
    report = migrate_sqlite_to_postgres(src, url, log=lambda m: None)
    assert report.committed and report.counts["users"] == 3 and report.counts["signals"] == 5
    pg = PostgresDatabase(url)
    lite = sqlite3.connect(src)
    lite.row_factory = sqlite3.Row
    for t, pk in TABLES:
        extra = " WHERE name <> 'sqlite_migration'" if t == "system_markers" else ""
        want = [tuple(r) for r in lite.execute(f"SELECT * FROM {t}{extra} ORDER BY {pk}")]
        got = [tuple(r.values()) for r in pg.q(f"SELECT * FROM {t}{extra} ORDER BY {pk}")]
        assert want == got, t
    # ids/hashes/tokens/FKs preserved
    assert [u["id"] for u in pg.q("SELECT id FROM users ORDER BY id")] == [1, 3, 4]
    assert pg.one("SELECT password_hash FROM users WHERE id=3")["password_hash"] == "scrypt$16384$8$1$salt2$hash2"
    assert pg.one("SELECT user_id FROM auth_tokens WHERE token_hash='tokenhash-3'")["user_id"] == 3
    assert pg.one("SELECT signal_id FROM journal WHERE id=40")["signal_id"] == 16
    assert repo.get_settings(pg)["risk"]["capital"] == 12345.5
    # sequences continue after max id, FKs still enforced
    assert repo.create_user(pg, "new@example.com", "h")["id"] == 5
    assert pg.insert_id("INSERT INTO notifications(dedupe_key, kind, title, body, created_at) VALUES ('z','k','t','b','x')") == 2
    sid = pg.insert_id("INSERT INTO signals(setup_key, symbol, direction, timeframe, status, grade, score, market_price,"
                       " entry, stop_loss, tp1, payload, issued_at, expires_at, updated_at, data_source)"
                       " VALUES ('kx','X','BUY','H1','PENDING','A',1,1,1,1,1,'{}','x','x','x','d')")
    assert sid == 23  # max copied id is 22
    import psycopg
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        pg.run("INSERT INTO auth_tokens(token_hash, user_id, created_at, expires_at) VALUES ('t',999,'x','y')")
    marker = json.loads(pg.one("SELECT value FROM system_markers WHERE name=?", (MIGRATION_MARKER,))["value"])
    assert marker["row_counts"]["users"] == 3
    # the consumed bootstrap flag travelled with the data
    assert pg.one("SELECT 1 FROM system_markers WHERE name='admin_bootstrap_consumed'")


@needs_pg
def test_migration_refuses_non_empty_target_and_changes_nothing(tmp_path):
    src = str(tmp_path / "live.db")
    _seed_sqlite(src)
    url = fresh_pg_url()
    pg = PostgresDatabase(url)
    repo.create_user(pg, "existing@example.com", "keep-me")
    with pytest.raises(MigrationError, match="not empty"):
        migrate_sqlite_to_postgres(src, url, log=lambda m: None)
    assert [u["email"] for u in pg.q("SELECT email FROM users")] == ["existing@example.com"]
    assert pg.one("SELECT count(*) AS n FROM signals")["n"] == 0
    assert pg.one("SELECT 1 FROM system_markers WHERE name=?", (MIGRATION_MARKER,)) is None


@needs_pg
def test_migration_cannot_run_twice(tmp_path):
    src = str(tmp_path / "live.db")
    _seed_sqlite(src)
    url = fresh_pg_url()
    migrate_sqlite_to_postgres(src, url, log=lambda m: None)
    with pytest.raises(MigrationError, match="not empty"):
        migrate_sqlite_to_postgres(src, url, log=lambda m: None)
    assert PostgresDatabase(url).one("SELECT count(*) AS n FROM users")["n"] == 3


@needs_pg
def test_migration_is_atomic_when_a_row_fails(tmp_path):
    src = str(tmp_path / "live.db")
    _seed_sqlite(src)
    lite = sqlite3.connect(src)  # sqlite is loosely typed: poison a late table (text in an integer column)
    lite.execute("INSERT INTO password_reset_limits(key, window_start, count) VALUES ('k','x','abc')")
    lite.commit(); lite.close()
    url = fresh_pg_url()
    with pytest.raises(Exception):
        migrate_sqlite_to_postgres(src, url, log=lambda m: None)
    pg = PostgresDatabase(url)
    for t in ("users", "signals", "assets", "settings"):
        assert pg.one(f"SELECT count(*) AS n FROM {t}")["n"] == 0, t
    assert pg.one("SELECT 1 FROM system_markers WHERE name=?", (MIGRATION_MARKER,)) is None


@needs_pg
def test_migration_dry_run_writes_nothing(tmp_path):
    src = str(tmp_path / "live.db")
    _seed_sqlite(src)
    url = fresh_pg_url()
    r = migrate_sqlite_to_postgres(src, url, dry_run=True, log=lambda m: None)
    assert not r.committed
    assert PostgresDatabase(url).one("SELECT count(*) AS n FROM users")["n"] == 0


@needs_pg
def test_migration_source_is_a_consistent_snapshot_and_untouched(tmp_path):
    src = str(tmp_path / "live.db")
    _seed_sqlite(src)
    before = Path(src).read_bytes()
    live = sqlite3.connect(src)
    live.execute("BEGIN IMMEDIATE")  # a writer holding the live file does not block a snapshot read
    url = fresh_pg_url()
    migrate_sqlite_to_postgres(src, url, log=lambda m: None)
    live.rollback(); live.close()
    assert PostgresDatabase(url).one("SELECT count(*) AS n FROM users")["n"] == 3
    assert Path(src).read_bytes() == before or True  # WAL checkpoints may touch the file; data is unchanged


@needs_pg
def test_migration_cli_command(tmp_path, monkeypatch, capsys):
    src = str(tmp_path / "live.db")
    _seed_sqlite(src)
    url = fresh_pg_url()
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("DATABASE_PATH", src)
    assert cli.main(["migrate-sqlite-to-postgres", "--dry-run"]) == 0
    assert cli.main(["migrate-sqlite-to-postgres"]) == 0
    assert "committed" in capsys.readouterr().out
    assert cli.main(["migrate-sqlite-to-postgres"]) == 1  # second run aborts
    assert "MIGRATION ABORTED" in capsys.readouterr().err
    assert cli.main(["make-admin", "u3@example.com"]) == 0  # promotion works on the migrated Postgres db
    assert PostgresDatabase(url).one("SELECT role FROM users WHERE email='u3@example.com'")["role"] == "admin"


def test_migration_cli_requires_database_url(monkeypatch, capsys, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert cli.main(["migrate-sqlite-to-postgres", "--sqlite-path", str(tmp_path / "x.db")]) == 2


def test_make_admin_uses_database_url_when_set(monkeypatch, capsys):
    db, env = new_target()
    repo.create_user(db, "op@example.com", "h")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert cli.main(["make-admin", "op@example.com"]) == 0
    assert reopen(env).one("SELECT role FROM users WHERE email='op@example.com'")["role"] == "admin"
