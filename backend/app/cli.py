"""Offline server administration CLI.

Run from the backend/ directory on the server (same environment as the running app,
so DATABASE_PATH points at the live database):

    python -m app.cli make-admin user@example.com

This is the ONLY way the admin role is granted. Self-registration over the API always
creates role=user accounts, so nobody can claim admin by registering an address first.
The command talks to the SQLite database directly; it works while the server is running
(SQLite WAL mode) and never touches the HTTP API.
"""
from __future__ import annotations

import argparse
import sys

from .config import Settings
from .db import repo
from .db.database import Database
from .services import auth as authsvc


def make_admin(email: str, database_path: str, out=None, err=None) -> int:
    """Promote an existing registered user to admin. Returns a process exit code."""
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    email = authsvc.normalize_email(email)
    if not authsvc.valid_email(email):
        print(f"error: '{email}' is not a valid email address", file=err)
        return 2
    db = Database(database_path)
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli",
                                     description="Offline server administration commands.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("make-admin", help="promote an existing registered user to admin")
    p.add_argument("email", help="email address of the registered user to promote")
    args = parser.parse_args(argv)

    cfg = Settings()  # same env as the server: DATABASE_PATH selects the database
    if args.command == "make-admin":
        return make_admin(args.email, cfg.database_path)
    parser.error(f"unknown command: {args.command}")  # pragma: no cover
    return 2


if __name__ == "__main__":
    sys.exit(main())
