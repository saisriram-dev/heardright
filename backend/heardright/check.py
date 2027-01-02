"""Gives every lesson file in a folder its exam again, and fails if one scores too low. Run it from the repo folder:

    $env:PYTHONPATH = "backend"
    python -m heardright check demo-course/ --min 80

With CACHE_ONLY=1 it uses only saved answers. If one is missing it fails, and never passes by accident.
"""
import argparse
import sys
from pathlib import Path
from typing import NamedTuple

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.ai.cache import NotSaved
from app.ai.common import AIError
from app.ai.languages import get_language
from app.models import Attempt, Block, Fix, Question, Source
from app.pipeline.grade import percent
from app.pipeline.heard import build_heard
from app.pipeline.listen import listen

RUN_LOCALLY = "Run heardright locally first"


class LessonFile(BaseModel):
    """One lesson in demo-course/. The shapes inside are the ones of models.py."""
    id: str
    language: str
    class_level: int
    source: Source                        # with the credit and the licence of the book
    blocks: list[Block] = Field(min_length=1)
    descriptions: list[Fix] = []
    exam: list[Question] = Field(min_length=1)  # only the kept questions

    @model_validator(mode="after")
    def parts_must_fit(self):
        ids = {block.id for block in self.blocks}
        if not all(question.about in ids for question in self.exam):
            raise ValueError("a question points at a missing block")
        if not all(fix.block_id in ids for fix in self.descriptions):
            raise ValueError("a description points at a missing block")
        if not (self.source.credit.strip() and self.source.licence.strip()):
            raise ValueError("the credit and the licence of the book are missing")
        return self


class Result(NamedTuple):
    name: str
    language: str = ""
    score: int | None = None              # None = not scored
    passed: bool = False
    problem: str = ""
    broken: dict[str, list[Question]] = {}  # block id -> the questions about it that failed
    lesson: LessonFile | None = None


def check_file(path: Path, least: int) -> Result:
    try:
        lesson = LessonFile.model_validate_json(path.read_text(encoding="utf-8"))
        language = get_language(lesson.language).english_name
        heard = build_heard(lesson.blocks, {fix.block_id: fix.description for fix in lesson.descriptions}, lesson.language)
        attempts: dict[str, Attempt] = listen(heard.content.text, lesson.exam, lesson.language)
    except NotSaved:
        return Result(path.stem, problem=f"{RUN_LOCALLY}. There is no saved answer for this lesson as it is now.")
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, one['loc'])) or 'lesson'}: {one['msg']}" for one in error.errors()[:3])
        return Result(path.stem, problem=f"This lesson file is not right: {problems}")
    except (AIError, ValueError) as error:
        return Result(path.stem, problem=str(error))
    score = percent(list(attempts.values()))
    broken: dict[str, list[Question]] = {}
    for question in lesson.exam:
        if not attempts[question.id].passed:
            broken.setdefault(question.about, []).append(question)
    return Result(lesson.id, language, score, score >= least, broken=broken, lesson=lesson)


def check_folder(folder: Path, least: int) -> list[Result]:
    return [check_file(path, least) for path in sorted(folder.glob("*.json"))]


# What a person reads

def table(results: list[Result], least: int) -> str:
    rows = [("Lesson", "Language", "Score", "Result")]
    rows += [(one.name, one.language or "-", "not scored" if one.score is None else str(one.score),
              "pass" if one.passed else "FAIL") for one in results]
    widths = [max(len(row[column]) for row in rows) for column in range(4)]
    lines = ["  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip() for row in rows]
    return "\n".join([*lines, f"A lesson needs {least} or more."])


def figure_name(lesson: LessonFile, block_id: str) -> str:
    block = next(block for block in lesson.blocks if block.id == block_id)
    name = f"{'Figure' if block.type == 'figure' else 'Part'} {block_id} ({_one_line(block.content.en)[:100]})"
    if block.type == "figure" and not any(fix.block_id == block_id for fix in lesson.descriptions):
        name += ", which has no description,"
    return name


def not_approved(lesson: LessonFile) -> list[str]:
    return [fix.block_id for fix in lesson.descriptions if fix.state == "proposed"]


def details(results: list[Result]) -> list[str]:
    lines = []
    for one in results:
        if one.problem:
            lines.append(f"{one.name}: {one.problem}")
        for block_id, questions in one.broken.items():
            lines.append(f"{one.name}: {figure_name(one.lesson, block_id)} broke {len(questions)} of {len(one.lesson.exam)} "
                         f"questions: {', '.join(question.id for question in questions)}")
        if one.lesson and (waiting := not_approved(one.lesson)):
            lines.append(f"{one.name}: a person has not approved these descriptions yet: {', '.join(waiting)}")
    return lines


def summary(results: list[Result], least: int) -> str:
    """Markdown for the pull request page."""
    good = bool(results) and all(one.passed for one in results)
    lines = [f"## HeardRight: {'every lesson passed' if good else 'not ready to go out'}", "",
             f"Can a blind student answer the exam from the spoken words alone? A lesson needs {least} or more.", "",
             "| Lesson | Language | Score | Result |", "|---|---|---|---|"]
    lines += [f"| {_cell(one.name)} | {one.language or '-'} | {'not scored' if one.score is None else one.score} | "
              f"{'✅ pass' if one.passed else '❌ fail'} |" for one in results]
    lines += ["", *(f"- {_cell(line)}" for line in details(results))]
    for one in results:
        for block_id, questions in one.broken.items():
            lines += ["", f"<details><summary>{_cell(one.name)}: the questions that {_cell(block_id)} broke</summary>", "",
                      *(f"- {_cell(question.id)}: {_cell(question.ask.en)}" for question in questions), "", "</details>"]
    if not results:
        lines += ["", "No lesson files were found."]
    return "\n".join(lines) + "\n"


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _cell(text: str) -> str:
    """Words from a lesson file are only words: they can never become a tag, a link or a new column."""
    text = _one_line(text).replace("&", "&amp;").replace("<", "&lt;").replace("@", "&#64;")
    return "".join("\\" + letter if letter in "\\|`*_[]" else letter for letter in text)


def main(words: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="heardright", description="Check lessons before they go out.")
    check = parser.add_subparsers(dest="command", required=True).add_parser("check", help="give every lesson its exam")
    check.add_argument("folder", type=Path, help="the folder with the lesson files, one JSON for each lesson")
    check.add_argument("--min", type=int, default=80, dest="least", choices=range(1, 101), metavar="1-100", help="the lowest score that passes")
    check.add_argument("--summary", type=Path, help="also write a short summary in Markdown to this file")
    chosen = parser.parse_args(words)
    sys.stdout.reconfigure(encoding="utf-8")
    results = check_folder(chosen.folder, chosen.least)
    if chosen.summary:
        chosen.summary.write_text(summary(results, chosen.least), encoding="utf-8", newline="\n")
    if not results:
        print(f"No lesson files were found in {chosen.folder}, so nothing was checked.")
        return 1
    print("\n".join([table(results, chosen.least), *details(results)]))
    return 0 if all(one.passed for one in results) else 1
