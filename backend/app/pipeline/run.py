"""Joins all steps into one Report. Run it from backend/:

    python -m app.pipeline.run --book te --page 83

It first says the most AI calls it could make, and starts only after you type go.
Every finished step is saved in data/demo/<id>/. If a run stops halfway, the same command carries on from there.
"""
import argparse
import hashlib
import json
import logging
import re
import sys
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import get_args

from app.ai import calls, eyes, speech, spend
from app.ai.cache import write_json
from app.ai.common import AIError
from app.ai.languages import LANGUAGES, get_language
from app.models import Attempt, Bilingual, Heard, Question, Report, Run, Source, Step, StepName
from app.pipeline.books import get_book
from app.pipeline.describe import RULES, figures_of
from app.pipeline.export import lesson_html
from app.pipeline.grade import grade
from app.pipeline.page_image import PageError, book_page
from app.pipeline.plan import MOST_SENDS, MOST_SENDS_WITH_SHAPE, Most, most_calls, most_eyes_sends
from app.pipeline.work import Saved, Work
from app.settings import BACKEND_DIR, settings

log = logging.getLogger("heardright.run")
REPORTS_DIR = BACKEND_DIR / "data" / "demo"
CARRY_ON = "Everything finished so far is saved. Start the same run again to carry on from here."
UPLOAD_AGAIN = "Nothing was kept from this run. Please upload the page again."  # the files of an upload are deleted


class Stopped(AIError):
    """The run cannot go on. The message is in plain words."""


def start_run(id: str) -> Run:
    return Run(id=id, steps=[Step(name=name) for name in get_args(StepName)])


@calls.one_run()
def run_page(image: bytes, *, id: str, language: str, class_level: int, source: Source,
             is_sample: bool = False, agreed: Most | None = None, folder: Path | None = None, if_it_stops: str = CARRY_ON,
             tell: Callable[[Run], None] = lambda run: None) -> Run:
    """Makes the report and the offline lesson. The Run says how it went, and is saved after every change.

    agreed = the most calls a person said yes to. If the page turns out to need more, the run stops after the Reader.
    folder = where the files go, if not in data/demo. tell = called with the Run after every change.
    if_it_stops = what a person should do then. Uploads give UPLOAD_AGAIN.
    """
    folder = folder or _folder(id)
    run = start_run(id)

    def save_run() -> None:
        _save_run(folder, run)
        tell(run)

    _stop_if_approved(folder)
    work = _work(folder, image, language, class_level, is_sample)
    run.state = "running"
    step = run.steps[0]

    def begin(name: StepName) -> Step:
        nonlocal step
        step = next(one for one in run.steps if one.name == name)
        step.state = "running"
        save_run()
        return step

    def finish(detail: str) -> None:
        step.state, step.detail = "done", detail
        save_run()

    try:
        begin("read_page")
        blocks = work.blocks()
        if agreed:
            _stop_if_more(most_calls(work), agreed)
        figures = len(figures_of(blocks))
        finish(f"Read the page: {_count(len(blocks), 'block')}, {figures} of them {'a figure' if figures == 1 else 'figures'}.")

        begin("write_exam")
        written = len(work.written())
        finish(f"Wrote {_count(written, 'question')}.")

        begin("check_exam")
        exam = work.exam()
        detail = _exam_words(exam, written)
        if weak := work.weak():
            step.detail = detail
            raise Stopped(f"This page was not scored: {weak} No score was made, and no figure was described. "
                          "Choose another page.")
        finish(detail)

        begin("listen_before")
        finish(_score_words("Without descriptions", work.before()))

        begin("describe")
        work.first_fixes()
        finish(f"Described {_count(figures, 'figure')}.")

        begin("listen_after")
        first = work.first_after()
        if work.still_missing():
            step.detail = "Some figure questions still fail, so the Describer tries once more."
            save_run()
            work.second_after()
        fixes, after = work.result()
        finish(_score_words("With descriptions", after) + _retry_words(work, first))

        begin("speak")
        heard_before, problem_before = _heard(work.heard([]), language)
        heard_after, problem_after = _heard(work.heard(fixes), language)
        problem = problem_before or problem_after
        finish(f"Some audio could not be made, so the words are shown instead. {problem}" if problem
               else "Made audio of the lesson before and after.")

        before = work.before()
        exam = [question.model_copy(update={"before": before.get(question.id), "after": after.get(question.id)})
                for question in exam]
        report = Report(
            id=id, is_sample=is_sample, created_at=datetime.now(timezone.utc), language=language, class_level=class_level,
            source=source, same_page_in=_same_page_in(folder, language, source),
            page_image_url=f"/files/{id}/page.png", blocks=blocks, exam=exam,
            heard_before=heard_before, heard_after=heard_after, fixes=fixes, scores=grade(exam),
            models_used={"eyes": eyes.model_name(), "listener": settings.listener_model or "",
                         "voice": settings.tts_model or ""})
        (folder / "page.png").write_bytes(image)
        save_report(folder, report, image)
        run.state, run.report_id = "done", id
    except (AIError, PageError) as error:
        _fail(run, step, str(error) if isinstance(error, Stopped) else f"{error} {if_it_stops}")
    except BaseException as error:
        _fail(run, step, "You stopped the run. " + if_it_stops if isinstance(error, KeyboardInterrupt)
              else "Something in our own code went wrong. " + if_it_stops)
        save_run()
        raise
    save_run()
    return run


def save_report(folder: Path, report: Report, image: bytes) -> None:
    """The report and its offline lesson always change together."""
    (folder / "lesson.html").write_text(lesson_html(report, image), encoding="utf-8", newline="\n")
    write_json(folder / "report.json", report.model_dump(mode="json"))


def load_report(id: str) -> Report:
    return Report.model_validate_json((_folder(id) / "report.json").read_text(encoding="utf-8"))


def _heard(words: Bilingual, language: str) -> tuple[Heard, str | None]:
    """The sound is extra. Whatever goes wrong with it, the words stay and the run goes on."""
    try:
        sound = speech.speak(words.text, language)
    except AIError as error:
        return Heard(content=words), str(error)
    except Exception as error:
        log.warning("Speech failed: %s", type(error).__name__)
        return Heard(content=words), f"The voice gave something we could not use ({type(error).__name__})."
    return Heard(content=words, audio_url=f"/audio/{sound.path.name}", seconds=sound.seconds), None


# Saving

def _folder(id: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", id):
        raise Stopped("The id may only have small letters, numbers and hyphens, like clix-te-83.")
    return REPORTS_DIR / id


def _work(folder: Path, image: bytes, language: str, class_level: int, is_sample: bool) -> Work:
    """Carries on with the saved steps if the last run of this same page did not finish.

    The "eyes" model is part of the name, so one report never mixes answers of two models.
    """
    page = hashlib.sha256(json.dumps([hashlib.sha256(image).hexdigest(), language, class_level, is_sample,
                                      eyes.model_name()]).encode()).hexdigest()
    steps, last_run = folder / "steps.json", folder / "run.json"
    saved = Saved(page=page, rules=RULES)
    if steps.exists() and last_run.exists():
        finished = Run.model_validate_json(last_run.read_text(encoding="utf-8")).state == "done"
        old = Saved.model_validate_json(steps.read_text(encoding="utf-8"))
        if old.page == page and not finished:
            saved = old
            if old.rules != RULES:  # the exam stays, but everything that came from the old descriptions is made again
                saved = old.model_copy(update={"rules": RULES, "first_fixes": None, "first_after": None,
                                               "second_fixes": None, "second_after": None})
    return Work(image, language, class_level, saved, lambda now: write_json(steps, now.model_dump(mode="json")))


def _save_run(folder: Path, run: Run) -> None:
    write_json(folder / "run.json", run.model_dump(mode="json"))


def _same_page_in(folder: Path, language: str, source: Source) -> dict[str, str]:
    """These links are written by hand, so a new run of the same page keeps them."""
    path = folder / "report.json"
    if not path.exists():
        return {}
    old = Report.model_validate_json(path.read_text(encoding="utf-8"))
    return old.same_page_in if (old.language, old.source.page) == (language, source.page) else {}


def _stop_if_approved(folder: Path) -> None:
    """A new run would write over the report, and with it what a person approved or corrected."""
    path = folder / "report.json"
    if path.exists() and any(fix.state != "proposed" for fix in
                             Report.model_validate_json(path.read_text(encoding="utf-8")).fixes):
        raise Stopped(f"A person has already approved or edited descriptions in {folder.name}. "
                      "Use another --id, so their work is not lost.")


def _stop_if_more(needed: Most, agreed: Most) -> None:
    if any(now > then for now, then in zip(needed, agreed)):
        raise Stopped("This page has more on it than expected, so it could need more AI calls than you agreed to. "
                      "Only the Reader was used, and its answer is saved. Start the same run again to see the new number.")


def _fail(run: Run, step: Step, problem: str) -> None:
    run.state, run.error, step.state = "failed", problem, "failed"
    step.detail = step.detail or "This step did not finish."


# Plain sentences for the screen

def _count(number: int, thing: str) -> str:
    return f"{number} {thing}{'' if number == 1 else 's'}"


def _exam_words(exam: list[Question], written: int) -> str:
    extra = f"Wrote {_count(len(exam) - written, 'more question')}. " if len(exam) > written else ""
    why = [q.dropped_because for q in exam if not q.kept]
    reasons = [f"{why.count(reason)} {words}" for reason, words in (
        ("guessable", "that anyone could guess"), ("unclear", "that the page does not answer clearly"),
        ("repeat", "that asked the same thing again"), ("drawing", "about how a line is drawn")) if reason in why]
    dropped = f" Dropped {', '.join(reasons)}." if reasons else " Dropped none."
    return f"{extra}Kept {len(exam) - len(why)} of {_count(len(exam), 'question')}.{dropped}"


def _score_words(when: str, attempts: dict[str, Attempt]) -> str:
    return f"{when}, the Listener got {sum(a.passed for a in attempts.values())} of {_count(len(attempts), 'question')} right."


def _retry_words(work: Work, first: dict[str, Attempt]) -> str:
    if not work.still_missing():
        return ""
    if work.retry_helped():
        return f" The first description gave {sum(a.passed for a in first.values())}, so the Describer tried once more."
    return " The Describer tried once more, but that did not help, so the first description stays."


# The command

def _ask_to_start(most: Most) -> bool:
    print("\nThe most new AI calls this run could make, after using saved answers and with the one retry for each figure:")
    print(f'  {eyes.service()} "eyes" ({eyes.model_name()}): {most.eyes}')
    print(f"  Sarvam text ({settings.listener_model}): {most.text}")
    print(f"  Sarvam voice ({settings.tts_model}): {most.voice}")
    print("If a service is busy or answers in the wrong shape, the same call is sent again. At the very worst that makes:")
    print(f"  {eyes.service()} {most_eyes_sends(most.eyes)}, Sarvam text {most.text * MOST_SENDS_WITH_SHAPE}, "
          f"Sarvam voice {most.voice * MOST_SENDS}")
    print(spend.summary())
    if settings.cache_only:
        print("CACHE_ONLY is on, so no AI can be called. The run stops at the first answer that is not saved.")
    try:
        return input("Type go to start, or anything else to stop: ").strip().lower() == "go"
    except EOFError:
        return False


def show_run(run: Run) -> None:
    print("\nSteps:")
    for step in run.steps:
        print(f"  {step.name}: {step.state}. {step.detail}".rstrip())
    if run.state != "done":
        print(f"\nPROBLEM: {run.error}")
        return
    report, folder = load_report(run.report_id), _folder(run.report_id)
    print(f"\nScore before: {report.scores.before}. Score after: {report.scores.after}.")
    for fix in report.fixes:
        print(f"\nFigure {fix.block_id} ({fix.words} words, {fix.tries} of 2 tries, {fix.state}):"
             f"\n  {fix.description.text}\n  In English: {fix.description.en}")
    for name, heard in (("before", report.heard_before), ("after", report.heard_after)):
        print(f"Audio {name}: {speech.AUDIO_DIR / Path(heard.audio_url).name if heard.audio_url else 'none'}")
    lesson = folder / "lesson.html"
    print(f"Lesson: {lesson} ({lesson.stat().st_size / 1000:.0f} KB)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Turn one book page into a report and an offline lesson.")
    parser.add_argument("--book", required=True, choices=list(LANGUAGES), help="language code of the book")
    parser.add_argument("--page", required=True, type=int, help="PDF page number, counted from 1")
    parser.add_argument("--id", help="name of the report, for example clix-hare-tortoise")
    chosen = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="  note: %(message)s", stream=sys.stdout)
    id = chosen.id or f"clix-{chosen.book}-{chosen.page}"
    try:
        book = get_book(chosen.book)
        image = book_page(book.path, chosen.page)
        folder = _folder(id)
        _stop_if_approved(folder)
        most = most_calls(_work(folder, image, chosen.book, book.class_level, False))
        print(f"{get_language(chosen.book).english_name} book, PDF page {chosen.page}, report {id}")
        if not _ask_to_start(most):
            print("Stopped. No AI was called.")
            return 0
    except (AIError, PageError) as error:
        print(f"\nPROBLEM: {error}\nNo AI was called.")
        return 1
    calls.reset()
    try:
        run = run_page(image, id=id, language=chosen.book, class_level=book.class_level, source=book.source(chosen.page), agreed=most)
    except KeyboardInterrupt:
        print("\nYou stopped the run. " + CARRY_ON)
        return 1
    show_run(run)
    print(f'\n"Eyes" requests sent: {calls.requests[eyes.model_name()]}')
    print(spend.summary())
    return 0 if run.state == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
