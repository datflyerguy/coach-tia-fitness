"""Database layer — PostgreSQL via psycopg 3.

Replaces the original SQLite file-on-disk setup. The reason is operational,
not technical taste: the app runs on a host with an ephemeral filesystem, so
a SQLite file was wiped on every deploy, silently taking every signup, lead,
purchase and completed workout with it.

The call-site style from the SQLite version is preserved on purpose —
`db.execute(sql, params).fetchone()` / `.fetchall()` and `db.commit()` — so
the model and route code reads the same as before. Two deliberate
differences:

  * `?` placeholders are rewritten to psycopg's `%s` here, so query strings
    throughout the app stay in the style they were written in. (Nothing in
    this codebase puts a literal `?` or `%` inside a SQL string; if that
    ever changes, this is the function to revisit.)
  * Postgres has no `cursor.lastrowid`. Inserts that need the new row's id
    call `db.insert_id(...)`, which appends `RETURNING id`.
"""
import os
import re

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from flask import g, current_app

# Timestamps are stored as TEXT in UTC ('YYYY-MM-DD HH:MM:SS'), matching what
# SQLite's datetime('now') produced, so stored values, template output and the
# streak logic all keep behaving exactly as they did before the move.
UTC_NOW = "to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')"
# Same instant in the ISO 'T' form used by consultations.scheduled_at, which is
# written by Python's datetime.isoformat().
UTC_NOW_ISO = "to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD\"T\"HH24:MI:SS')"

_pool = None


def _qmark_to_pyformat(sql: str) -> str:
    """`?` -> `%s`, leaving anything inside single-quoted SQL literals alone."""
    out = []
    in_literal = False
    for ch in sql:
        if ch == "'":
            in_literal = not in_literal
        if ch == "?" and not in_literal:
            out.append("%s")
        else:
            out.append(ch)
    return "".join(out)


class Connection:
    """sqlite3-style facade over a pooled psycopg connection."""

    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, params=()):
        cur = self.raw.cursor(row_factory=dict_row)
        # psycopg only interprets '%' when parameters are supplied, so pass
        # None rather than an empty tuple for parameterless statements.
        cur.execute(_qmark_to_pyformat(sql), params if params else None)
        return cur

    def insert_id(self, sql, params=()):
        """INSERT and return the new row's id (Postgres has no lastrowid)."""
        row = self.execute(sql.rstrip().rstrip(";") + " RETURNING id", params).fetchone()
        return row["id"] if row else None

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()


def get_pool():
    """One pool per process. Opened lazily so importing the app doesn't
    require a reachable database (tests, `--help`, build steps)."""
    global _pool
    if _pool is None:
        dsn = current_app.config["DATABASE_URL"]
        if not dsn:
            raise RuntimeError(
                "DATABASE_URL is not set. Point it at a PostgreSQL database "
                "(on Render: the Internal Database URL of the Postgres instance)."
            )
        _pool = ConnectionPool(
            dsn,
            min_size=1,
            # Render's smallest Postgres allows 100 connections; this app runs
            # 2 gunicorn workers, so 5 each leaves plenty of headroom.
            max_size=5,
            open=True,
            kwargs={"autocommit": False},
        )
    return _pool


def get_db():
    """Request-scoped connection, borrowed from the pool and returned in
    teardown. Mirrors the previous get_db() contract exactly."""
    if "db" not in g:
        g._db_cm = get_pool().connection()
        g.db = Connection(g._db_cm.__enter__())
    return g.db


def close_db(e=None):
    cm = g.pop("_db_cm", None)
    g.pop("db", None)
    if cm is not None:
        # psycopg's pool context manager commits on clean exit and rolls back
        # if an exception is passed in, then returns the connection to the pool.
        cm.__exit__(type(e) if e else None, e, None)


def init_db(app):
    """Create tables if they aren't there yet. The schema is written with
    IF NOT EXISTS throughout, so this is safe to run on every boot."""
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r") as f:
        schema_sql = f.read()
    with app.app_context():
        db = get_db()
        db.raw.execute(schema_sql)
        db.commit()
        close_db()


def database_is_empty(app):
    """True when the catalog hasn't been loaded yet, which is what first-boot
    seeding keys off. Checked by querying, not by looking for a file — the
    file-existence check the SQLite version used has no equivalent here."""
    with app.app_context():
        db = get_db()
        try:
            row = db.execute("SELECT COUNT(*) AS c FROM programs").fetchone()
            return row["c"] == 0
        except psycopg.Error:
            db.rollback()
            return True
        finally:
            close_db()


def register_db(app):
    app.teardown_appcontext(close_db)
