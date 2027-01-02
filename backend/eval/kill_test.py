"""Does a description really help? This decides whether we go on. Run it from backend/:

    python -m eval.kill_test --book te --pages 83 85 90

For each page: make the exam, test the Listener with no descriptions, describe the figures, test the Listener again.
It first says how many "eyes" calls it needs, and starts only after you type go.
Every AI answer is saved when it arrives, so a stopped run carries on from there when you run it again.
"""
import argparse
import logging
import sys
from collections import Counter
from dataclasses import dataclass

from app.ai import calls, eyes
from app.ai.cache import NotSaved
from app.ai.common import AIError
from app.ai.languages import LANGUAGES, get_language
from app.models import Block, Fix, Question, Scores
from app.pipeline.books import get_book
from app.pipeline.check_exam import GUESSES, check_exam
from app.pipeline.describe import describe_figures, figures_of
from app.pipeline.exam_rules import why_too_weak
from app.pipeline.grade import grade
from app.pipeline.heard import build_heard
from app.pipeline.listen import NOT_SAID, listen
from app.pipeline.page_image import PageError, book_page
from app.pipeline.plan import only_saved
from app.pipeline.read_page import read_page
from app.pipeline.write_exam import write_exam
from eval.exam_preview import show_calls

NOT_MEASURED = "Not measured"


@dataclass
class PageResult:
    page: int
    blocks: list[Block]
    exam: list[Question]
    fixes: list[Fix]
    scores: Scores | None  # None = the exam is too weak, so nothing was measured
    weak: str | None = None  # why it is too weak


def run_page(image: bytes, page: int, language: str) -> PageResult:
    blocks = read_page(image, language)
    exam = check_exam(image, blocks, write_exam(image, blocks, language), language)
    kept = [question for question in exam if question.kept]
    weak = why_too_weak(exam, blocks)
    if weak:
        return PageResult(page, blocks, exam, [], None, weak)
    before = listen(build_heard(blocks, {}, language).content.text, kept, language)
    # The first try only, with no retry. app/pipeline/run.py asks with the same words, so the saved answer is shared.
    fixes = describe_figures(image, blocks, language, get_book(language).class_level)
    descriptions = {fix.block_id: fix.description for fix in fixes}
    after = listen(build_heard(blocks, descriptions, language).content.text, kept, language)
    exam = [question.model_copy(update={"before": before.get(question.id), "after": after.get(question.id)})
            for question in exam]
    return PageResult(page, blocks, exam, fixes, grade(exam))


def eyes_calls_needed(image: bytes, language: str) -> tuple[int, int]:
    """The fewest and the most new "eyes" calls for this page. Looks only at saved answers and never calls an AI.

    Reader 1, Examiner 1, Sighted checker 1, Describer 1 for each figure. If the exam is too weak, one more
    Examiner and Sighted checker. If it is still too weak after that, the page is not scored and the Describer is not needed.
    """
    with only_saved():
        calls.answers.clear()
        try:
            blocks = read_page(image, language)
        except NotSaved:
            return 4, 6  # with one figure. may_start says that more figures need more calls
        try:
            describe_figures(image, blocks, language, get_book(language).class_level)
            describer = 0
        except NotSaved:
            describer = len(figures_of(blocks)) - sum(answer.schema == "DescriberAnswer" for answer in calls.answers)
        try:
            exam = check_exam(image, blocks, write_exam(image, blocks, language), language)
            needed = 0 if why_too_weak(exam, blocks) else describer
            return needed, needed
        except NotSaved:
            saved = Counter(answer.schema for answer in calls.answers)

    exams, checks = saved["ExaminerAnswer"], saved["SightedCheckerAnswer"]
    most = 4 - exams - checks
    if checks == 0:
        fewest = 2 - exams + describer
    elif exams == 2 or saved["GuesserAnswer"] >= GUESSES:
        fewest = most   # the extra round has started, or we already know it is needed. After it the exam may be too weak
    else:
        fewest = describer  # the Guesser is not finished, so the extra round may or may not come
    return fewest, most + describer


def may_start(images: dict[int, bytes], language: str) -> bool:
    """Says what the run needs and waits for "go"."""
    print(f'\n"Eyes" calls this run needs ({eyes.model_name()}), after using saved answers:')
    needs = {page: eyes_calls_needed(image, language) for page, image in images.items()}
    for page, need in needs.items():
        print(f"  page {page}: {_range(*need)}")
    print(f"  in total: {_range(*map(sum, zip(*needs.values())))}")
    print("A page that was never read before is counted with one figure. Each further figure needs one more call.")
    print(f"If {eyes.service()} is busy or answers in the wrong shape, we ask again, at most 2 times for each call. "
          f"The whole run stops at {calls.MOST_EYES_PER_RUN} calls.")
    try:
        return input("Type go to start, or anything else to stop: ").strip().lower() == "go"
    except EOFError:
        return False


def _range(fewest: int, most: int) -> str:
    return str(most) if fewest == most else f"{fewest} to {most}"


def show_results(results: list[PageResult], pages: list[int]) -> None:
    """Pages that did not finish stay in the table as "Not measured"."""
    done = {result.page: result for result in results}
    print("\n| Page | Questions kept | Before | After | Jump |\n|---|---|---|---|---|")
    jumps = []
    for page in pages:
        result = done.get(page)
        if result is None or result.scores is None:
            kept = f"{sum(q.kept for q in result.exam)} of {len(result.exam)}, exam too weak" if result else NOT_MEASURED
            print(f"| {page} | {kept} | {NOT_MEASURED} | {NOT_MEASURED} | {NOT_MEASURED} |")
            continue
        scores = result.scores
        jumps.append(scores.after - scores.before)
        print(f"| {page} | {scores.kept} of {scores.asked} | {scores.before} | {scores.after} | {jumps[-1]:+d} |")
    for result in results:
        if result.weak:
            print(f"\nPage {result.page}: {result.weak} This page is not scored.")
    if not jumps:
        print(f"\nAverage jump: {NOT_MEASURED}")
        return
    print(f"\nAverage jump: {sum(jumps) / len(jumps):+.1f} points, over {len(jumps)} of {len(pages)} pages")
    show_failures([result for result in results if result.scores])


def show_failures(results: list[PageResult]) -> None:
    failed = [(result, question) for result in results for question in result.exam
              if question.kept and not question.after.passed]
    print(f"\nQuestions that still fail: {len(failed)}")
    if failed:
        print("The reasons are worked out from the votes. No person has checked them.")
    for result, question in failed:
        block = next(block for block in result.blocks if block.id == question.about)
        description = next((fix.description.en for fix in result.fixes if fix.block_id == block.id), None)
        votes = "; ".join(_choice(question, choice) for choice in question.after.choices)
        print(f"\n  Page {result.page}, {question.id} ({question.kind}, needs {block.type} {block.id}): {question.ask.en}")
        print(f"    Right answer: {question.options[question.answer].en}")
        print(f"    Votes: {votes}")
        print(f"    Likely reason: {likely_reason(question, block)}")
        print(f"    What was heard for {block.id}: {description or block.content.en}")


def likely_reason(question: Question, block: Block) -> str:
    source = "description" if block.type == "figure" else "printed text"
    choices = question.after.choices
    favourite, votes = Counter(choices).most_common(1)[0]
    if votes < 2:
        reason = f"The votes do not agree, so the {source} is probably not clear enough about this."
    elif favourite == NOT_SAID:
        reason = f"The Listener did not find the answer in the {source}. It is probably missing, or hard to recognise."
    else:
        reason = (f"The Listener understood something else. Either the {source} is wrong or easy to misunderstand, "
                  "or the answer key is wrong.")
    return reason + (" It passed before, so the description made it worse." if question.before.passed else "")


def _choice(question: Question, choice: int) -> str:
    return "the lesson doesn't say" if choice == NOT_SAID else question.options[choice].en


def main() -> int:
    parser = argparse.ArgumentParser(description="Listener scores before and after a description.")
    parser.add_argument("--book", required=True, choices=list(LANGUAGES), help="language code of the book")
    parser.add_argument("--pages", required=True, type=int, nargs="+", help="PDF page numbers, counted from 1")
    chosen = parser.parse_args()
    pages = list(dict.fromkeys(chosen.pages))
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="  note: %(message)s", stream=sys.stdout)

    results: list[PageResult] = []
    try:
        images = {page: book_page(get_book(chosen.book).path, page) for page in pages}
        print(f"{get_language(chosen.book).english_name} book, PDF pages {', '.join(map(str, pages))}")
        if not may_start(images, chosen.book):
            print("Stopped. No AI was called.")
            return 0
    except (AIError, PageError) as error:
        print(f"\nPROBLEM: {error}\nNo AI was called.")
        return 1

    problem = None
    try:
        for page, image in images.items():
            print(f"Testing page {page} ...")
            results.append(run_page(image, page, chosen.book))
    except AIError as error:
        problem = str(error)
    except KeyboardInterrupt:
        problem = "You stopped the run."
    show_results(results, pages)
    if problem:
        print(f"\nPROBLEM: {problem}\nThe answers so far are saved. Run the same command again to carry on from here.")
    show_calls()
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(main())
