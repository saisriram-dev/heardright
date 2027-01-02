"""Scores one chosen book page, with the same steps as the real run but no audio. Run it from backend/:

    python -m eval.pages --book te --page 82
    python -m eval.pages --from-reports        the finished pages in data/demo, with no AI calls

The pages were chosen before the scores were seen. They are in chosen_pages.json, and no other page can be scored here.
Every step is saved in eval/results/, so the same command carries on. A finished page is never done twice.
"""
import argparse
import hashlib
import json
import logging
import sqlite3
import sys
import time
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, TypeVar
from unittest import mock

from pydantic import BaseModel

from app import stats
from app.ai import cache, calls, eyes, sarvam, spend
from app.ai.cache import NotSaved, write_json
from app.ai.common import AIError
from app.ai.languages import get_language
from app.models import Question, Report, Scores
from app.pipeline import run
from app.pipeline.books import get_book
from app.pipeline.describe import _stop_if_covered, figures_of
from app.pipeline.grade import grade
from app.pipeline.page_image import PageError, book_page
from app.pipeline.plan import MOST_SENDS_WITH_SHAPE, Most, most_calls, most_eyes_sends, only_saved
from app.pipeline.work import Saved, Work
from app.settings import BACKEND_DIR, settings

CHOSEN = json.loads((BACKEND_DIR / "eval" / "chosen_pages.json").read_text(encoding="utf-8"))  # the first book is the main one
NOT_MEASURED = "Not measured yet"
Shape = TypeVar("Shape", bound=BaseModel)


class Busy(AIError):
    """Another terminal is doing this."""


class PageRecord(BaseModel):
    """One page in eval/results/. steps has the exam, the votes and the descriptions, answers has what every AI said."""
    name: str                                    # te-82
    language: str
    page: int
    report: str | None = None                    # the id in data/demo, if it came from there
    state: Literal["not finished", "scored", "not scored"] = "not finished"
    why: str | None = None
    date: datetime | None = None
    models: dict[str, str] = {}
    scores: Scores | None = None
    steps: Saved = Saved()
    answers: dict[str, dict] = {}

    @property
    def finished(self) -> bool:
        return self.state != "not finished"


# Shared by planted_mistakes.py and repeat.py

def patiently(do: Callable):
    """Windows refuses to read or replace a file at the moment another terminal has it open. Then try again, for 5 seconds."""
    for _ in range(50):
        try:
            return do()
        except PermissionError:
            time.sleep(0.1)
    return do()


def read(path: Path, shape: type[Shape]) -> Shape | None:
    return patiently(lambda: shape.model_validate_json(path.read_text(encoding="utf-8"))) if path.exists() else None


def write(path: Path, data: BaseModel | dict) -> None:
    data = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
    patiently(lambda: write_json(path, data))


def start() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="  note: %(message)s", stream=sys.stdout)


@contextmanager
def locked(name: str, wait: float = 0):
    """Only one terminal at a time can be inside. Windows lets go of it even if the program is killed."""
    folder = stats.RESULTS_DIR / "locks"
    folder.mkdir(parents=True, exist_ok=True)
    lock = sqlite3.connect(folder / f"{name}.db", timeout=wait, isolation_level=None)
    try:
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError:
            raise Busy(f"Another terminal is already working on {name}.") from None
        yield
    finally:
        lock.close()


@contextmanager
def recorded(answers: dict[str, dict]):
    """Puts a copy of every AI answer that is used inside this into answers."""
    load, save = cache.load_answer, cache.save

    def note(key):
        answers[key] = {name: value for name, value in cache.load(key).items() if name != "prompt"}

    def load_and_note(key, schema):
        found = load(key, schema)
        if found is not None:
            note(key)
        return found

    def save_and_note(key, **answer):
        save(key, **answer)
        note(key)

    with mock.patch.object(cache, "load_answer", load_and_note), mock.patch.object(cache, "save", save_and_note):
        yield


def models_now() -> dict[str, str]:
    return {"eyes": eyes.model_name(), "listener": settings.listener_model or "", "thinking": sarvam.REASONING_EFFORT}


def stop_if_other_models(name: str, models: dict[str, str]) -> None:
    """Scores made with different models must never stand in one table."""
    now = models_now()
    if other := [f"{job}: {model}, now {now[job]}" for job, model in models.items() if job in now and model != now[job]]:
        raise AIError(f"{name} was made with other models than your settings say ({'; '.join(other)}). "
                      'For Claude, type this first: $env:EYES_PROVIDER = "claude_code"')


def may_start(needs: list[Most]) -> bool:
    """needs = one for each page or run. Says the most calls and waits for "go"."""
    most_eyes, text = sum(need.eyes for need in needs), sum(need.text for need in needs)
    print("\nThe most new AI calls this can make, after using saved answers:")
    print(f'  {eyes.service()} "eyes" ({eyes.model_name()}): {most_eyes}')
    print(f"  Sarvam text ({settings.listener_model}): {text}")
    print("If a service is busy or answers in the wrong shape, the same call is sent again. At the very worst that makes:")
    print(f"  {eyes.service()} {sum(most_eyes_sends(need.eyes) for need in needs)}, Sarvam text {text * MOST_SENDS_WITH_SHAPE}")
    print(spend.summary())
    try:
        return input("Type go to start, or anything else to stop: ").strip().lower() == "go"
    except EOFError:
        return False


# One page

def open_record(path: Path, language: str, page: int, image: bytes) -> PageRecord:
    """Carries on with what is saved. Steps of an unfinished page that was made with other models are not used."""
    same = hashlib.sha256(json.dumps([hashlib.sha256(image).hexdigest(), language, models_now()]).encode()).hexdigest()
    old = read(path, PageRecord)
    if old and (old.finished or old.steps.page == same):
        return old
    return PageRecord(name=f"{language}-{page}", language=language, page=page, models=models_now(), steps=Saved(page=same))


def work_of(record: PageRecord, image: bytes = b"", save: Callable[[], None] = lambda: None) -> Work:
    return Work(image, record.language, get_book(record.language).class_level, record.steps, lambda steps: save())


def covered(work: Work) -> str | None:
    """Why no figure can be described without showing a printed question, or None. Calls no AI and saves nothing."""
    copy = Work(work.image, work.language, work.class_level, work.saved.model_copy(deep=True))
    try:
        with only_saved():
            for figure in figures_of(copy.blocks()):
                _stop_if_covered(figure, copy.blocks())
    except NotSaved:
        return None
    except AIError as error:
        return str(error)


def most(record: PageRecord, image: bytes) -> Most:
    work = work_of(record, image)
    return Most(0, 0, 0) if covered(work) else most_calls(work)._replace(voice=0)


def score(record: PageRecord, image: bytes, save: Callable[[], None], agreed: Most | None = None) -> None:
    """The steps of run.py without the audio. agreed = the most calls a person said yes to."""
    def save_step():
        record.date = datetime.now(timezone.utc)
        save()

    work = work_of(record, image, save_step)
    record.why = None
    try:
        with calls.one_run(), recorded(record.answers):
            work.blocks()
            if agreed:
                run._stop_if_more(most(record, image), agreed)
            if why := covered(work) or work.weak():
                record.state, record.why = "not scored", why
            else:
                work.before()
                work.result()
                record.state, record.scores = "scored", grade(exam_of(record))
    except AIError as error:
        record.why = str(error)
        raise
    finally:
        save_step()


def exam_of(record: PageRecord) -> list[Question]:
    """Every question with its votes. Only for a page whose steps are all done."""
    before, after = record.steps.before, work_of(record).result()[1]
    return [question.model_copy(update={"before": before.get(question.id), "after": after.get(question.id)})
            for question in record.steps.exam]


# All pages

def page_file(language: str, page: int) -> Path:
    return stats.RESULTS_DIR / f"{language}-{page}.json"


def records() -> dict[tuple[str, int], PageRecord | None]:
    """Every chosen page in order, the main book first. None = not started."""
    chosen = [(language, page) for language, book in CHOSEN.items() for page in book["pages"]]
    return {key: read(page_file(*key), PageRecord) for key in chosen}


def rebuild() -> None:
    """pages.json has only the main language. Every other language has its own file."""
    with locked("pages", wait=60):
        found = records()
        for number, language in enumerate(CHOSEN):
            scored = [{"page": page, "language": language, "before": record.scores.before, "after": record.scores.after}
                      for (code, page), record in found.items() if code == language and record and record.state == "scored"]
            write(stats.RESULTS_DIR / ("pages.json" if number == 0 else f"pages_{language}.json"), {"pages": scored})


def add_reports() -> int:
    """Goes through each finished report again with saved answers only, and checks that the scores are the same."""
    problems = 0
    for path in sorted(run.REPORTS_DIR.glob("*/report.json")):
        report = Report.model_validate_json(path.read_text(encoding="utf-8"))
        language, page = report.language, report.source.page
        if report.is_sample or page not in CHOSEN.get(language, {"pages": []})["pages"]:
            continue
        target, image = page_file(language, page), (path.parent / "page.png").read_bytes()
        try:
            with locked(f"{language}-{page}"):
                record = open_record(target, language, page, image)
                if record.finished:
                    print(f"{record.name}: already there.")
                    continue
                stop_if_other_models(report.id, report.models_used)
                with only_saved():
                    score(record, image, save=lambda: None)
                if record.scores != report.scores:
                    raise AIError(f"the saved answers do not give the same scores as the report {report.id}.")
                record.report, record.date = report.id, report.created_at
                write(target, record)
                print(f"{record.name}: taken from {report.id}.")
        except AIError as error:
            print(f"{language}-{page}: PROBLEM, not added: {error}")
            problems = 1
    return problems


def show_page(record: PageRecord) -> None:
    print(f"\n{record.name}: {record.state}.{f' {record.why}' if record.why else ''}")
    if record.scores:
        print(f"Before {record.scores.before}, after {record.scores.after}.")
    exam, trap = record.steps.exam or [], CHOSEN[record.language]["traps"].get(str(record.page))
    dropped = [question.dropped_because for question in exam if not question.kept]
    print(f"Questions kept: {len(exam) - len(dropped)} of {len(exam)}. "
          f"Dropped: {', '.join(f'{dropped.count(reason)} {reason}' for reason in dict.fromkeys(dropped)) or 'none'}.")
    if trap and exam:
        print(f"\nTRAP PAGE: {trap} Dropped as unclear: {dropped.count('unclear')}. "
              "Read the list: does any KEPT question need those names?")
        for question in exam:
            print(f"  {question.id} {'KEPT' if question.kept else f'dropped, {question.dropped_because}'}: {question.ask.en}")


def show_table() -> None:
    print("\n| Book | Page | Questions kept | Before | After |\n|---|---|---|---|---|")
    for (language, page), record in records().items():
        cells = [NOT_MEASURED] * 3
        if record and record.scores:
            cells = [f"{record.scores.kept} of {record.scores.asked}", record.scores.before, record.scores.after]
        elif record and record.finished:
            cells = ["not scored"] * 3
        print(f"| {get_language(language).english_name} | {page} | {' | '.join(map(str, cells))} |")


def one_page(language: str, page: int) -> int:
    image, path = book_page(get_book(language).path, page), page_file(language, page)
    with locked(f"{language}-{page}"):
        record = open_record(path, language, page, image)
        if record.finished:
            print("This page is already finished, so nothing is done again.")
        else:
            for other in filter(None, records().values()):
                if other.finished:
                    stop_if_other_models(other.name, other.models)
            agreed = most(record, image)
            print(f"{get_language(language).english_name} book, PDF page {page}")
            if not may_start([agreed]):
                print("Stopped. No AI was called.")
                return 0
            try:
                score(record, image, lambda: write(path, record), agreed)
            finally:
                print(spend.summary())
        rebuild()
        show_page(record)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Score one chosen book page, without audio.")
    parser.add_argument("--book", choices=list(CHOSEN), help="language code of the book")
    parser.add_argument("--page", type=int, help="PDF page number, counted from 1")
    parser.add_argument("--from-reports", action="store_true", help="take the finished pages from data/demo, no AI calls")
    chosen = parser.parse_args()
    start()
    if not chosen.from_reports and chosen.page not in CHOSEN.get(chosen.book, {"pages": []})["pages"]:
        parser.error("give --book and --page of a page in eval/chosen_pages.json, or --from-reports")
    code = 0
    try:
        if chosen.from_reports:
            code = add_reports()
            rebuild()
        else:
            code = one_page(chosen.book, chosen.page)
    except (AIError, PageError) as error:
        print(f"\nPROBLEM: {error}\nEverything finished so far is saved. Run the same command again to carry on.")
        code = 1
    except KeyboardInterrupt:
        print("\nYou stopped it. Everything finished so far is saved. Run the same command again to carry on.")
        code = 1
    show_table()
    return code


if __name__ == "__main__":
    sys.exit(main())
