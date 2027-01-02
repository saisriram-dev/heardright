"""Saves uploaded reports, runs, the answers of the human listening test and the Sarvam spending. SQLite on a laptop, Postgres if DATABASE_URL is set.

Demo reports are not here: they are files in data/demo/ (see reports.py).
The page picture is kept in the database too, because the disk of the online server is emptied when it restarts.
"""
import sqlite3
import threading
import time
from contextlib import contextmanager
from typing import NamedTuple

from app.models import Report, Run
from app.settings import BACKEND_DIR, settings

DB_FILE = BACKEND_DIR / "data" / "heardright.db"
KEEP_DAYS = 7
VISIT_SECONDS = 24 * 60 * 60

TABLES = (
    "CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, created DOUBLE PRECISION NOT NULL, report TEXT NOT NULL, page {bytes} NOT NULL)",
    "CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, created DOUBLE PRECISION NOT NULL, run TEXT NOT NULL)",
    # What a listener chose. No name and no address. Nothing links a person's first lesson to their second one.
    'CREATE TABLE IF NOT EXISTS listening_answers ("group" TEXT NOT NULL, language TEXT NOT NULL, lesson TEXT NOT NULL, '
    'version TEXT NOT NULL, question_id TEXT NOT NULL, choice INTEGER NOT NULL, "time" DOUBLE PRECISION NOT NULL, screen_reader TEXT NOT NULL)',
    # Only remembers which page comes next, for one day. sent = how many lessons are answered.
    'CREATE TABLE IF NOT EXISTS listening_visits (code TEXT PRIMARY KEY, created DOUBLE PRECISION NOT NULL, "group" TEXT NOT NULL, '
    'language TEXT NOT NULL, screen_reader TEXT NOT NULL, sent INTEGER NOT NULL)',
    # One row: everything ever spent on Sarvam. See ai/spend.py.
    "CREATE TABLE IF NOT EXISTS sarvam_spend (id INTEGER PRIMARY KEY, text_tokens_in BIGINT NOT NULL, text_tokens_out BIGINT NOT NULL, "
    "voice_characters BIGINT NOT NULL, rupees DOUBLE PRECISION NOT NULL)",
)
_ready: set[str] = set()  # the databases whose tables exist
_making = threading.Lock()  # Postgres fails if two threads make the same table at the same moment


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


# The listening test

class Visit(NamedTuple):
    code: str
    group: str
    language: str
    screen_reader: str
    sent: int


def start_visit(code: str, group: str, language: str, screen_reader: str) -> None:
    _do("DELETE FROM listening_visits WHERE created <= ?", time.time() - VISIT_SECONDS)
    _do('INSERT INTO listening_visits (code, created, "group", language, screen_reader, sent) VALUES (?, ?, ?, ?, ?, 0)',
        code, time.time(), group, language, screen_reader)


def load_visit(code: str) -> Visit | None:
    rows = _do('SELECT code, "group", language, screen_reader, sent FROM listening_visits WHERE code = ? AND created > ?',
               code, time.time() - VISIT_SECONDS)
    return Visit(*rows[0]) if rows else None


def save_listening(visit: Visit, answers: list[tuple]) -> bool:
    """All answers of one lesson or none. False = they were already sent."""
    with _open() as (connection, postgres):
        def do(sql, *values):
            return connection.execute(sql.replace("?", "%s") if postgres else sql, values)
        if do("UPDATE listening_visits SET sent = sent + 1 WHERE code = ? AND sent = ?", visit.code, visit.sent).rowcount != 1:
            return False
        now = time.time()
        for answer in answers:
            do('INSERT INTO listening_answers ("group", language, lesson, version, question_id, choice, "time", screen_reader) '
               "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", *answer, now, visit.screen_reader)
        return True


def listening_answers(lesson: str, language: str, since: float) -> list[tuple[str, str, int]]:
    return _do('SELECT version, question_id, choice FROM listening_answers WHERE lesson = ? AND language = ? AND "time" >= ?',
               lesson, language, since)


def all_listening() -> list[tuple]:
    return _do('SELECT "group", language, lesson, version, question_id, choice, "time", screen_reader FROM listening_answers '
               'ORDER BY "time", lesson, question_id')


# The Sarvam spending

def load_spend() -> tuple[int, int, int, float] | None:
    """text tokens in, text tokens out, voice characters, rupees. None = nothing was ever written down here."""
    rows = _do("SELECT text_tokens_in, text_tokens_out, voice_characters, rupees FROM sarvam_spend WHERE id = 1")
    return rows[0] if rows else None


def start_spend(*so_far) -> None:
    """Only the first time. It can never write over a total that is already there."""
    _do("INSERT INTO sarvam_spend (id, text_tokens_in, text_tokens_out, voice_characters, rupees) VALUES (1, ?, ?, ?, ?) "
        "ON CONFLICT (id) DO NOTHING", *so_far)


def add_spend(*more) -> None:
    """The database does the adding, so two runs at the same time cannot lose each other's part."""
    _do("UPDATE sarvam_spend SET text_tokens_in = text_tokens_in + ?, text_tokens_out = text_tokens_out + ?, "
        "voice_characters = voice_characters + ?, rupees = rupees + ? WHERE id = 1", *more)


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
        with _making:
            if name not in _ready:
                for table in TABLES:
                    connection.execute(table.format(bytes="BYTEA" if address else "BLOB"))
                connection.commit()
                _ready.add(name)
        yield connection, bool(address)
        connection.commit()
    finally:
        connection.close()
