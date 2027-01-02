"""How much does a score move by itself? Scores Telugu page 83 five times from nothing. Run it from backend/:

    python -m eval.repeat

No run uses an answer from data/cache or from another run. Each run has its own folder in eval/results/repeat/.
A stopped run carries on with its own answers. You can start the same command in several terminals:
each one takes the next run that nobody is doing.
"""
import sys
from pathlib import Path
from unittest import mock

from app import stats
from app.ai import cache, spend
from app.ai.common import AIError
from app.pipeline.books import get_book
from app.pipeline.page_image import PageError, book_page
from eval.pages import (CHOSEN, NOT_MEASURED, Busy, PageRecord, locked, may_start, most, open_record, records, score, start,
                        stop_if_other_models, write)

LANGUAGE, PAGE, RUNS = next(iter(CHOSEN)), 83, 5  # the main book


def folder(number: int) -> Path:
    return stats.RESULTS_DIR / "repeat" / f"run-{number}"


def one_run(number: int, image: bytes) -> tuple[PageRecord, Path]:
    path = folder(number) / f"{LANGUAGE}-{PAGE}.json"
    return open_record(path, LANGUAGE, PAGE, image), path


def own_answers(number: int):
    """Inside this, only the answers of this one run are seen, and new ones are saved there."""
    return mock.patch.object(cache, "CACHE_DIR", folder(number) / "answers")


def need(number: int, image: bytes):
    with own_answers(number):
        return most(one_run(number, image)[0], image)


def show(image: bytes) -> None:
    print("\n| Run | Questions kept | Before | After |\n|---|---|---|---|")
    found = [one_run(number, image)[0] for number in range(1, RUNS + 1)]
    for number, record in enumerate(found, 1):
        scores = record.scores
        cells = f"{scores.kept} of {scores.asked} | {scores.before} | {scores.after}" if scores else \
            " | ".join([f"not scored: {record.why}" if record.finished else NOT_MEASURED] * 3)
        print(f"| {number} | {cells} |")
    scored = [record.scores for record in found if record.scores]
    if not all(record.finished for record in found) or not scored:
        print(f"Lowest and highest: {NOT_MEASURED}")
        return
    for name in ("before", "after"):
        values = [getattr(scores, name) for scores in scored]
        print(f"{name.capitalize()}: lowest {min(values)}, highest {max(values)}, from {len(values)} scored runs")


def main() -> int:
    start()
    problem = None
    try:
        image = book_page(get_book(LANGUAGE).path, PAGE)
        open_runs = [number for number in range(1, RUNS + 1) if not one_run(number, image)[0].finished]
        if open_runs:
            for number in set(range(1, RUNS + 1)) - set(open_runs):
                stop_if_other_models(f"Run {number}", one_run(number, image)[0].models)
            if normal := records()[LANGUAGE, PAGE]:
                stop_if_other_models(normal.name, normal.models)
            print(f"Page {LANGUAGE}-{PAGE}, {len(open_runs)} of {RUNS} runs are not finished.")
            if not may_start([need(number, image) for number in open_runs]):
                print("Stopped. No AI was called.")
                return 0
        for number in open_runs:
            try:
                with locked(f"repeat-{number}"), own_answers(number):
                    record, path = one_run(number, image)
                    if not record.finished:
                        print(f"Run {number} ...", flush=True)
                        score(record, image, lambda: write(path, record), most(record, image))
            except Busy as error:
                print(error)
    except (AIError, PageError) as error:
        problem = f"PROBLEM: {error}"
    except KeyboardInterrupt:
        problem = "You stopped it."
    if problem:
        print(f"\n{problem}\nEverything finished so far is saved. Run the same command again to carry on.")
    show(image)
    print(spend.summary())
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(main())
