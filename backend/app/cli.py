"""Operator CLI. Run from the backend/ directory in the same environment as the server, so
DATABASE_URL (PostgreSQL, production) or DATABASE_PATH (SQLite, local dev) points at the live
database. DATABASE_URL wins when both are set.

    python -m app.cli make-admin user@example.com
    python -m app.cli migrate-sqlite-to-postgres --sqlite-path /path/to/trader.db [--dry-run]

make-admin is the operator-controlled way to grant the admin role (besides the one-time launch
bootstrap endpoint). It talks to the database directly: no HTTP, no password, no email-based
auto-promotion. Self-registration over the API always creates role=user accounts.

migrate-sqlite-to-postgres is an explicit one-off command; the server never migrates anything
at startup. It aborts without changes unless the target Postgres database is empty.
"""
from __future__ import annotations

import argparse
import sys

from .config import Settings
from .db import repo
from .db.database import open_database
from .services import auth as authsvc


def make_admin(email: str, database_path: str | None = None, out=None, err=None,
               database_url: str | None = None) -> int:
    """Promote an existing registered user to admin. Returns a process exit code."""
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    email = authsvc.normalize_email(email)
    if not authsvc.valid_email(email):
        print(f"error: '{email}' is not a valid email address", file=err)
        return 2
    cfg = Settings()
    if database_url is not None:
        cfg.database_url = database_url
    if database_path is not None:
        cfg.database_path = database_path
    db = open_database(cfg)
    try:
        user = repo.get_user_by_email(db, email)
        if user is None:
            print(f"error: no registered user with email '{email}'. "
                  "Register the account in the app first, then re-run this command.", file=err)
            return 1
        if user["role"] == "admin":
            print(f"'{email}' is already admin (user id {user['id']}); nothing to do.", file=out)
            return 0
        repo.set_user_role(db, user["id"], "admin")
        print(f"promoted '{email}' (user id {user['id']}) to admin. "
              "Role applies immediately, including to existing sessions.", file=out)
        return 0
    finally:
        db.close()


def migrate(sqlite_path: str, database_url: str | None, dry_run: bool, out=None, err=None) -> int:
    from .db.migrate import MigrationError, migrate_sqlite_to_postgres
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    if not database_url:
        print("error: DATABASE_URL is not set (it must point at the EMPTY target Postgres database)", file=err)
        return 2
    try:
        report = migrate_sqlite_to_postgres(sqlite_path, database_url, dry_run=dry_run,
                                            log=lambda m: print(m, file=out))
    except MigrationError as e:
        print(f"MIGRATION ABORTED, nothing was changed: {e}", file=err)
        return 1
    print("row counts (sqlite snapshot == postgres, every row verified):", file=out)
    for line in report.lines():
        print(line, file=out)
    print("committed; marker 'sqlite_migration' written." if report.committed else "dry run: nothing committed.",
          file=out)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Operator commands.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("make-admin", help="promote an existing registered user to admin")
    p.add_argument("email", help="email address of the registered user to promote")
    m = sub.add_parser("migrate-sqlite-to-postgres",
                       help="copy a SQLite database into an EMPTY Postgres database (DATABASE_URL)")
    m.add_argument("--sqlite-path", help="SQLite file to copy (default: DATABASE_PATH)")
    m.add_argument("--dry-run", action="store_true", help="do everything, verify, then roll back")
    args = parser.parse_args(argv)

    cfg = Settings()  # same env as the server
    if args.command == "make-admin":
        return make_admin(args.email, cfg.database_path, database_url=cfg.database_url)
    if args.command == "migrate-sqlite-to-postgres":
        return migrate(args.sqlite_path or cfg.database_path, cfg.database_url, args.dry_run)
    parser.error(f"unknown command: {args.command}")  # pragma: no cover
    return 2


if __name__ == "__main__":
    sys.exit(main())
