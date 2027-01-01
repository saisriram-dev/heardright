"""Saves uploaded reports and runs. SQLite on a laptop, Postgres if DATABASE_URL is set.

Demo reports are not here: they are files in data/demo/ (see reports.py).
The page picture is kept in the database too, because the disk of the online server is emptied when it restarts.
"""
import sqlite3
import time
from contextlib import contextmanager

from app.models import Report, Run
from app.settings import BACKEND_DIR, settings

DB_FILE = BACKEND_DIR / "data" / "heardright.db"
KEEP_DAYS = 7

TABLES = (
    "CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, created DOUBLE PRECISION NOT NULL, report TEXT NOT NULL, page {bytes} NOT NULL)",
    "CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, created DOUBLE PRECISION NOT NULL, run TEXT NOT NULL)",
)
_ready: set[str] = set()  # the databases whose tables exist


def save_new_report(report: Report, page: bytes) -> None:
    _do("INSERT INTO reports (id, created, report, page) VALUES (?, ?, ?, ?)", report.id, time.time(), report.model_dump_json(), page)


def change_report(report: Report) -> None:
    _do("UPDATE reports SET report = ? WHERE id = ?", report.model_dump_json(), report.id)


def load_report(id: str) -> Report | None:
    rows = _do("SELECT report FROM reports WHERE id = ? AND created > ?", id, _oldest())
    return Report.model_validate_json(rows[0][0]) if rows else None


def load_page(id: str) -> bytes | None:
    rows = _do("SELECT page FROM reports WHERE id = ? AND created > ?", id, _oldest())
    return bytes(rows[0][0]) if rows else None


def all_reports() -> list[Report]:
    """The newest first."""
    rows = _do("SELECT report FROM reports WHERE created > ? ORDER BY created DESC", _oldest())
    return [Report.model_validate_json(row[0]) for row in rows]


def save_run(run: Run) -> None:
    _do("INSERT INTO runs (id, created, run) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET run = excluded.run",
        run.id, time.time(), run.model_dump_json())


def load_run(id: str) -> Run | None:
    rows = _do("SELECT run FROM runs WHERE id = ?", id)
    return Run.model_validate_json(rows[0][0]) if rows else None


def all_runs() -> list[Run]:
    return [Run.model_validate_json(row[0]) for row in _do("SELECT run FROM runs")]


def delete_old() -> None:
    """Uploaded reports, their pictures and their runs go after 7 days."""
    for table in ("reports", "runs"):
        _do(f"DELETE FROM {table} WHERE created <= ?", _oldest())


def _oldest() -> float:
    return time.time() - KEEP_DAYS * 24 * 60 * 60


def _do(sql: str, *values) -> list[tuple]:
    """One statement, saved at once."""
    with _open() as (connection, postgres):
        cursor = connection.execute(sql.replace("?", "%s") if postgres else sql, values)
        return cursor.fetchall() if cursor.description else []


@contextmanager
def _open():
    address = settings.database_url.get_secret_value() if settings.database_url else None
    if address:
        import psycopg  # only needed online
        connection = psycopg.connect(address, connect_timeout=15)
    else:
        DB_FILE.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(DB_FILE, timeout=15)
    try:
        name = address or str(DB_FILE)
        if name not in _ready:
            for table in TABLES:
                connection.execute(table.format(bytes="BYTEA" if address else "BLOB"))
            _ready.add(name)
        yield connection, bool(address)
        connection.commit()
    finally:
        connection.close()
