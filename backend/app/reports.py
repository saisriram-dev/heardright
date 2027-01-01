"""Finds and changes reports. Demo reports are folders in data/demo/, uploaded ones are in the database."""
import logging
import re
import threading

from app import db
from app.ai import speech
from app.models import Heard, Report
from app.pipeline import run

log = logging.getLogger("heardright.reports")
changing = threading.RLock()  # hold this from loading a report until the changed one is saved


def load(id: str) -> Report | None:
    folder = _demo_folder(id)
    return run.load_report(id) if folder else db.load_report(id)


def page_picture(id: str) -> bytes | None:
    folder = _demo_folder(id)
    return (folder / "page.png").read_bytes() if folder else db.load_page(id)


def save_change(report: Report) -> None:
    folder = _demo_folder(report.id)
    if folder:
        run.save_report(folder, report, (folder / "page.png").read_bytes())
    else:
        db.change_report(report)


def all_reports() -> list[Report]:
    """Demo reports first, then the uploaded ones."""
    demos = []
    for path in sorted(run.REPORTS_DIR.glob("*/report.json")):
        try:
            if _demo_folder(path.parent.name):
                demos.append(run.load_report(path.parent.name))
        except ValueError as error:  # one damaged file must not hide the others
            log.error("The demo report %s is damaged: %s", path.parent.name, error)
    return demos + db.all_reports()


def for_screen(report: Report) -> Report:
    """If a sound file is gone, the address becomes null, so the screen shows the words instead of a broken player."""
    def check(heard: Heard | None) -> Heard | None:
        if heard and heard.audio_url and not (speech.AUDIO_DIR / heard.audio_url.rsplit("/", 1)[-1]).is_file():
            return heard.model_copy(update={"audio_url": None, "seconds": None})
        return heard
    return report.model_copy(update={"heard_before": check(report.heard_before), "heard_after": check(report.heard_after)})


def _demo_folder(id: str):
    """None if there is no finished demo report with this id. An id can never lead out of data/demo."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", id):
        return None
    folder = run.REPORTS_DIR / id
    return folder if (folder / "report.json").is_file() and (folder / "page.png").is_file() else None
