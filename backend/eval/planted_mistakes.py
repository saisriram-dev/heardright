"""Does the exam notice a wrong description? Run it from backend/, after all pages in chosen_pages.json are finished:

    python -m eval.planted_mistakes --prepare      picks the descriptions, no AI calls
    python -m eval.planted_mistakes                tests all mistakes, or --report te-83 for one lesson

--prepare writes eval/planted_mistakes.json with the descriptions only. The mistakes are then written into it by hand,
without looking at the exams. "Caught" = a question that passed with the real description fails with the wrong one.
"""
import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app import stats
from app.ai import calls, sarvam, spend
from app.ai.common import AIError
from app.ai.languages import get_language
from app.models import Attempt, Bilingual, Block
from app.pipeline.describe import figures_of
from app.pipeline.heard import build_heard
from app.pipeline.listen import VOTES, listen
from app.pipeline.plan import Most, _try, only_saved
from app.settings import BACKEND_DIR
from eval.pages import (NOT_MEASURED, Busy, PageRecord, locked, may_start, patiently, read, recorded, records, start,
                        stop_if_other_models, work_of, write)

FILE = BACKEND_DIR / "eval" / "planted_mistakes.json"
LESSONS, GOOD_SCORE = 10, 80
KINDS = ("number", "swap", "direction")

PROMPT = """This is the printed text of a page from a {language} school textbook:

<page>
{page}
</page>

The page also has a figure. This description of the figure is read aloud to a blind student:

<description>
{description}
</description>

You cannot see the figure. Is this description good? Answer yes or no."""


class DescriptionCheck(BaseModel):
    good: Literal["yes", "no"]


class Mistake(BaseModel):
    text: str = ""   # the whole description with one thing wrong
    what: str = ""   # what was changed, in English


class Lesson(BaseModel):
    lesson: str                    # te-83
    report: str | None = None      # its id in data/demo, if it has one
    figure: str
    description: str               # the real one
    mistakes: dict[Literal["number", "swap", "direction"], Mistake]


class Planted(BaseModel):
    lessons: list[Lesson]


class Result(BaseModel):
    """One mistake in eval/results/planted/. True = this check noticed it, None = not done yet."""
    lesson: str
    figure: str
    kind: str
    what: str
    description: str
    date: datetime | None = None
    models: dict[str, str] = {}
    code: bool | None = None
    sarvam: bool | None = None
    exam: bool | None = None
    failed: list[str] = []         # questions that passed before and fail now
    about_figure: list[str] = []   # those of them that are about this figure
    attempts: dict[str, Attempt] = {}
    answers: dict[str, dict] = {}

    @property
    def finished(self) -> bool:
        return None not in (self.code, self.sarvam, self.exam)


# Before: pick the descriptions

def main_graph(blocks: list[Block]) -> Block:
    """The biggest graph on the page, or the biggest figure if none is called a graph. The exam plays no part in it."""
    figures = figures_of(blocks)
    graphs = [figure for figure in figures if re.search(r"\bgraphs?\b", figure.content.en.lower())]
    return max(graphs or figures, key=lambda f: (f.box[2] - f.box[0]) * (f.box[3] - f.box[1]))


def prepare() -> None:
    if FILE.exists():
        raise AIError(f"{FILE.name} is already there. It is not written over.")
    found = records()
    if missing := [f"{language}-{page}" for (language, page), record in found.items() if not (record and record.finished)]:
        raise AIError(f"These pages are not finished yet: {', '.join(missing)}.")
    good = [record for record in found.values() if record.scores and record.scores.after >= GOOD_SCORE][:LESSONS]
    lessons = []
    for record in good:
        figure = main_graph(record.steps.blocks)
        fix = next(fix for fix in work_of(record).result()[0] if fix.block_id == figure.id)
        lessons.append(Lesson(lesson=record.name, report=record.report, figure=figure.id, description=fix.description.text,
                              mistakes={kind: Mistake() for kind in KINDS}))
    write(FILE, Planted(lessons=lessons))
    print(f"Wrote {FILE.name} with {len(lessons)} descriptions, {len(lessons) * len(KINDS)} mistakes to write.")
    if len(lessons) < LESSONS:
        print(f"Only {len(lessons)} lessons scored {GOOD_SCORE} or more, so there are fewer than {LESSONS}.")


# The checks

def load_lessons() -> list[Lesson]:
    if not FILE.exists():
        raise AIError(f"{FILE.name} is not there yet. Run this with --prepare first.")
    lessons = Planted.model_validate_json(FILE.read_text(encoding="utf-8")).lessons
    for lesson in lessons:
        texts = [lesson.mistakes[kind].text.strip() if kind in lesson.mistakes else "" for kind in KINDS]
        if not all(texts) or len({*texts, lesson.description}) != len(KINDS) + 1:
            raise AIError(f"{lesson.lesson} in {FILE.name} needs {len(KINDS)} different wrong descriptions.")
    return lessons


def result_file(lesson: Lesson, kind: str) -> Path:
    return stats.RESULTS_DIR / "planted" / f"{lesson.lesson}-{kind}.json"


def load_result(lesson: Lesson, kind: str) -> Result:
    """What is saved for this mistake. If its words have changed since then, it starts again."""
    mistake, old = lesson.mistakes[kind], read(result_file(lesson, kind), Result)
    if old and old.description == mistake.text:
        return old
    return Result(lesson=lesson.lesson, figure=lesson.figure, kind=kind, what=mistake.what, description=mistake.text)


def page_of(lesson: Lesson) -> PageRecord:
    record = next((one for one in records().values() if one and one.name == lesson.lesson and one.scores), None)
    if record is None:
        raise AIError(f"{lesson.lesson} has no score in eval/results/.")
    fixes = {fix.block_id: fix.description.text for fix in work_of(record).result()[0]}
    if fixes.get(lesson.figure) != lesson.description:
        raise AIError(f"The real description of {lesson.lesson} is not the one in {FILE.name}.")
    stop_if_other_models(lesson.lesson, {name: record.models[name] for name in ("listener", "thinking")})
    return record


def ask_exam(record: PageRecord, figure: str, description: str) -> dict[str, Attempt]:
    """The same exam in the same way as the page score. Only this one description is different."""
    said = {fix.block_id: fix.description for fix in work_of(record).result()[0]} | {figure: Bilingual(text=description)}
    kept = [question for question in record.steps.exam if question.kept]
    return listen(build_heard(record.steps.blocks, said, record.language).content.text, kept, record.language)


def ask_sarvam(record: PageRecord, description: str) -> DescriptionCheck:
    """The simple check to compare with. It gets the description and the printed text, never the picture or the exam."""
    page = "\n".join(block.content.text for block in sorted(record.steps.blocks, key=lambda block: block.order)
                     if block.type != "figure")
    return sarvam.ask(PROMPT.format(language=get_language(record.language).english_name, page=page, description=description),
                      DescriptionCheck)


def calls_left(lesson: Lesson, kind: str) -> Most:
    record, result = page_of(lesson), load_result(lesson, kind)
    with only_saved():
        exam = 0 if result.exam is not None else \
            _try(lambda: ask_exam(record, lesson.figure, result.description), VOTES, "ListenerAnswer")[1]
        simple = 0 if result.sarvam is not None else _try(lambda: ask_sarvam(record, result.description), 1, "DescriptionCheck")[1]
    return Most(0, exam + simple, 0)


def check(lesson: Lesson, kind: str) -> None:
    record, result = page_of(lesson), load_result(lesson, kind)
    result.models = {name: record.models[name] for name in ("listener", "thinking")}

    def save() -> None:
        result.date = datetime.now(timezone.utc)
        write(result_file(lesson, kind), result)

    with recorded(result.answers):
        result.code = not result.description.strip()  # code can only see whether there is a description
        if result.exam is None:
            passed = {id for id, attempt in work_of(record).result()[1].items() if attempt.passed}
            result.attempts = ask_exam(record, lesson.figure, result.description)
            result.failed = [id for id, now in result.attempts.items() if id in passed and not now.passed]
            about = {question.id for question in record.steps.exam if question.about == lesson.figure}
            result.about_figure = [id for id in result.failed if id in about]
            result.exam = bool(result.failed)
            save()
        if result.sarvam is None:
            result.sarvam = ask_sarvam(record, result.description).good == "no"
            save()


# After

def rebuild(lessons: list[Lesson]) -> str:
    """planted.json for app/stats.py and the table. Only finished mistakes count."""
    with locked("planted", wait=60):
        results = [load_result(lesson, kind) for lesson in lessons for kind in KINDS]
        done = [result for result in results if result.finished]

        def row(name: str, some: list[Result]) -> str:
            cells = [f"{sum(getattr(one, check) for one in some)} of {len(some)}" if some else NOT_MEASURED
                     for check in ("code", "sarvam", "exam")]
            return f"| {name} | {' | '.join(cells)} |"

        words = {True: "caught", False: "missed", None: NOT_MEASURED}
        table = "\n".join([
            "| Mistake | Code: is there a description? | Sarvam: is it good? | HeardRight exam |", "|---|---|---|---|",
            *(row(kind, [one for one in done if one.kind == kind]) for kind in KINDS), row("All", done), "",
            f"Finished: {len(done)} of {len(results)} mistakes, from {len(lessons)} descriptions.",
            f"Caught only by a question that is not about this figure: {sum(one.exam and not one.about_figure for one in done)}.", "",
            "| Lesson | Kind | What was changed | Code | Sarvam | Exam | Questions that now fail |", "|---|---|---|---|---|---|---|",
            *(f"| {one.lesson} | {one.kind} | {one.what} | {words[one.code]} | {words[one.sarvam]} | {words[one.exam]} | "
              f"{', '.join(one.failed) or '-'} |" for one in results)])
        if done:
            write(stats.RESULTS_DIR / "planted.json", {"planted": len(done), "caught": sum(one.exam for one in done)})
            patiently(lambda: (stats.RESULTS_DIR / "planted_table.md").write_text(table + "\n", encoding="utf-8", newline="\n"))
    return table


def main() -> int:
    parser = argparse.ArgumentParser(description="Plant mistakes in good descriptions and see which check notices them.")
    parser.add_argument("--prepare", action="store_true", help="pick the descriptions, no AI calls")
    parser.add_argument("--report", help="only one lesson: te-83, 83 or its report id")
    chosen = parser.parse_args()
    start()
    lessons, problem = [], None
    try:
        if chosen.prepare:
            prepare()
            return 0
        lessons = load_lessons()
        mine = [lesson for lesson in lessons
                if chosen.report in (None, lesson.lesson, lesson.lesson.split("-")[-1], lesson.report)]
        if not mine:
            raise AIError(f"There is no lesson {chosen.report} in {FILE.name}.")
        todo = [(lesson, kind) for lesson in mine for kind in KINDS if not load_result(lesson, kind).finished]
        if todo and not may_start([calls_left(*one) for one in todo]):
            print("Stopped. No AI was called.")
            return 0
        calls.reset()
        for lesson, kind in todo:
            try:
                with locked(f"{lesson.lesson}-{kind}"):
                    print(f"{lesson.lesson}, {kind} ...", flush=True)
                    check(lesson, kind)
            except Busy as error:
                print(error)
    except AIError as error:
        problem = f"PROBLEM: {error}"
    except KeyboardInterrupt:
        problem = "You stopped it."
    if problem:
        print(f"\n{problem}\nEverything finished so far is saved. Run the same command again to carry on.")
    if lessons:
        print(f"\n{rebuild(lessons)}")
    print(spend.summary())
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(main())
