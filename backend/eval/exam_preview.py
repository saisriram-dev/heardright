"""Shows the exam for one book page. Run it from backend/:  python -m eval.exam_preview --book te --page 83

Saved answers are used first, so running it again costs nothing.
If "eyes" is not available it stops. It never uses the weaker "fast" model.
"""
import argparse
import logging
import sys

from app.ai import calls, spend
from app.ai.common import AIError
from app.ai.languages import LANGUAGES, get_language
from app.pipeline.check_exam import check_exam
from app.pipeline.exam_rules import why_too_weak
from app.pipeline.page_image import PageError, book_page
from app.pipeline.read_page import read_page
from app.pipeline.write_exam import LETTERS, write_exam
from app.settings import BACKEND_DIR, settings

LESSONS = BACKEND_DIR / "data" / "lessons"
JOBS = {"ReaderAnswer": "Reader", "ExaminerAnswer": "Examiner",
        "SightedCheckerAnswer": "Sighted checker", "GuesserAnswer": "Guesser",
        "ListenerAnswer": "Listener", "DescriberAnswer": "Describer"}


def show(book: str, page: int) -> None:
    image = book_page(LESSONS / f"clix_science_{book}.pdf", page)
    blocks = read_page(image, book)
    print(f"\n{get_language(book).english_name} book, PDF page {page}\n\nBlocks the Reader found:")
    for block in blocks:
        print(f"  {block.id} {block.type}: {block.content.en}")

    exam = check_exam(image, blocks, write_exam(image, blocks, book), book)
    types = {block.id: block.type for block in blocks}
    print("\n| Id | Question | Right answer | Kind | Needs | From | Result |\n|---|---|---|---|---|---|---|")
    for q in exam:
        right = f"{LETTERS[q.answer]}. {q.options[q.answer].en}"
        result = "kept" if q.kept else f"DROPPED: {q.dropped_because}"
        print(f"| {q.id} | {q.ask.en} | {right} | {q.kind} | {types[q.about]} {q.about} | {q.written_by} | {result} |")
    dropped = [q.dropped_because for q in exam if not q.kept]
    print(f"\nAsked {len(exam)}, kept {len(exam) - len(dropped)}, "
          f"dropped as guessable {dropped.count('guessable')}, dropped as unclear {dropped.count('unclear')}, "
          f"dropped as repeats {dropped.count('repeat')}, "
          f"dropped for asking how a line is drawn {dropped.count('drawing')}.")
    weak = why_too_weak(exam, blocks)
    print(f"Page {page}: {weak} This page must not be scored." if weak else "This exam is strong enough to score.")


def show_calls() -> None:
    print("\nWho answered:")
    for answer in calls.answers:
        print(f"  {JOBS[answer.schema]}: {answer.model}{' (saved answer, no new call)' if answer.saved else ''}")
    print(f'"Eyes" calls used ({settings.gemini_eyes_model}): {calls.requests[settings.gemini_eyes_model]}')
    print(f'"Fast" calls used ({settings.gemini_fast_model}): {calls.requests[settings.gemini_fast_model]}')
    print(spend.summary())


def main() -> int:
    parser = argparse.ArgumentParser(description="Show the exam for one book page.")
    parser.add_argument("--book", required=True, choices=list(LANGUAGES), help="language code of the book")
    parser.add_argument("--page", required=True, type=int, help="PDF page number, counted from 1")
    chosen = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="  note: %(message)s", stream=sys.stdout)
    problem = None
    try:
        show(chosen.book, chosen.page)
    except (AIError, PageError) as error:
        problem = error
        print(f"\nPROBLEM: {error}")
    show_calls()
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(main())
