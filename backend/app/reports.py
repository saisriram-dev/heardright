"""Finds and changes reports. Demo reports are folders in data/demo/, uploaded ones are in the database.

The hand-made sample report is read straight from contract/ and can never be changed.
"""
import logging
import re
import threading

from app import db
from app.ai import speech
from app.models import Heard, Report
from app.pipeline import run
from app.settings import REPO_DIR

log = logging.getLogger("heardright.reports")
SAMPLE_ID = "sample-hare-tortoise"
SAMPLE = REPO_DIR / "contract" / "sample_report.json"
SAMPLE_PICTURE = REPO_DIR / "contract" / "sample-page.png"
changing = threading.RLock()  # hold this from loading a report until the changed one is saved


def load(id: str) -> Report | None:
    if id == SAMPLE_ID:
        return _sample()
    folder = _demo_folder(id)
    return run.load_report(id) if folder else db.load_report(id)


def is_upload(id: str) -> bool:
    return id != SAMPLE_ID and _demo_folder(id) is None


def page_picture(id: str) -> bytes | None:
    if id == SAMPLE_ID:
        return SAMPLE_PICTURE.read_bytes()
    folder = _demo_folder(id)
    return (folder / "page.png").read_bytes() if folder else db.load_page(id)


def save_change(report: Report) -> None:
    if report.id == SAMPLE_ID:
        raise ValueError("the sample report cannot be changed")
    folder = _demo_folder(report.id)
    if folder:
        run.save_report(folder, report, (folder / "page.png").read_bytes())
    else:
        db.change_report(report)


def list_reports() -> list[Report]:
    """The demo reports. The sample is there only while no real one is. Uploads are private, so they are never listed."""
    demos = []
    for path in sorted(run.REPORTS_DIR.glob("*/report.json")):
        try:
            if _demo_folder(path.parent.name):
                demos.append(run.load_report(path.parent.name))
        except ValueError as error:  # one damaged file must not hide the others
            log.error("The demo report %s is damaged: %s", path.parent.name, error)
    return demos if any(not report.is_sample for report in demos) else [*demos, _sample()]


def _sample() -> Report:
    return Report.model_validate_json(SAMPLE.read_text(encoding="utf-8"))


def for_screen(report: Report) -> Report:
    """If a sound file is gone, the address becomes null, so the screen shows the words instead of a broken player."""
    def check(heard: Heard | None) -> Heard | None:
        if heard and heard.audio_url and not speech.find_sound(heard.audio_url.rsplit("/", 1)[-1]):
            return heard.model_copy(update={"audio_url": None, "seconds": None})
        return heard
    return report.model_copy(update={"heard_before": check(report.heard_before), "heard_after": check(report.heard_after)})


def _demo_folder(id: str):
    """None if there is no finished demo report with this id. An id can never lead out of data/demo."""
    if id == SAMPLE_ID or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", id):
        return None
    folder = run.REPORTS_DIR / id
    return folder if (folder / "report.json").is_file() and (folder / "page.png").is_file() else None
