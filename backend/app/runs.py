"""Runs for uploaded pages. Two at the same time, the others wait their turn as "queued".

Only the picture of the chosen page is ever written to the disk, never the uploaded file itself.
When the run ends, its folder is deleted. A finished report and its page picture go into the database.
"""
import logging
import queue
import re
import secrets
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

from app import db
from app.ai import cache
from app.models import Report, Run, Source
from app.pipeline.run import run_page, start_run
from app.settings import BACKEND_DIR

log = logging.getLogger("heardright.runs")
UPLOADS_DIR = BACKEND_DIR / "uploads"
MOST_AT_ONCE = 2
RUNS_AN_HOUR = 6
HOUR = 60 * 60


class Job(NamedTuple):
    id: str
    language: str
    class_level: int
    source: Source


waiting: queue.Queue[Job] = queue.Queue()
_workers: list[threading.Thread] = []
_lock = threading.Lock()
_started: dict[str, list[float]] = defaultdict(list)  # visitor -> when their runs started. Never saved.


def start(image: bytes, *, language: str, class_level: int, title: str, page: int) -> Run:
    """Saves the page, puts the run in the queue and comes back at once."""
    db.delete_old()
    run = start_run(f"up-{secrets.token_hex(16)}")  # the only way to open this report, so nobody may guess it
    folder = UPLOADS_DIR / run.id
    folder.mkdir(parents=True)
    (folder / "page.png").write_bytes(image)
    db.save_run(run)
    waiting.put(Job(run.id, language, class_level, Source(title=title, page=page)))
    _start_workers()
    return run


def has_turn(visitor: str, use_it: bool = False) -> bool:
    """False = this visitor already started 6 runs in the last hour."""
    with _lock:
        now = time.time()
        for name in list(_started):
            _started[name] = [when for when in _started[name] if when > now - HOUR]
            if not _started[name]:
                del _started[name]
        if len(_started.get(visitor, [])) >= RUNS_AN_HOUR:
            return False
        if use_it:
            _started[visitor].append(now)
        return True


def clean_up() -> None:
    """When the server starts: runs that the last stop cut off are failed, and what they left behind is deleted."""
    db.delete_old()
    for run in db.all_runs():
        if run.state in ("queued", "running"):
            _fail(run, "The server restarted before this run was finished. Please upload the page again.")
    for folder in UPLOADS_DIR.glob("up-*"):
        if re.fullmatch(r"up-([0-9a-f]{16}){1,2}", folder.name):
            _delete(folder)


def _start_workers() -> None:
    with _lock:
        while len(_workers) < MOST_AT_ONCE:
            worker = threading.Thread(target=_work, daemon=True, name=f"run-{len(_workers) + 1}")
            _workers.append(worker)
            worker.start()


def _work() -> None:
    while True:
        job = waiting.get()
        try:
            _do(job)
        except Exception as error:
            log.error("Run %s could not be cleaned up: %s", job.id, type(error).__name__)
        finally:
            waiting.task_done()


def _do(job: Job) -> None:
    folder = UPLOADS_DIR / job.id

    def tell(run: Run) -> None:
        if run.state == "done":  # first the report, so that it is there when the screen hears "done"
            db.save_new_report(Report.model_validate_json((folder / "report.json").read_text(encoding="utf-8")), image)
        db.save_run(run)

    try:
        image = (folder / "page.png").read_bytes()
        with cache.for_upload():
            run_page(image, id=job.id, language=job.language, class_level=job.class_level, source=job.source,
                     folder=folder, tell=tell)
    except Exception as error:
        log.exception("Run %s failed in our own code: %s", job.id, type(error).__name__)
        _fail(db.load_run(job.id), "Something went wrong on our side. Please upload the page again.")
    finally:
        _delete(folder)


def _fail(run: Run, problem: str) -> None:
    for step in run.steps:
        if step.state == "running":
            step.state, step.detail = "failed", step.detail or "This step did not finish."
    run.state, run.report_id, run.error = "failed", None, problem
    db.save_run(run)


def _delete(folder: Path) -> None:
    """Only the files of this one run. There are never folders inside."""
    for file in folder.glob("*"):
        file.unlink(missing_ok=True)
    if folder.exists():
        folder.rmdir()
