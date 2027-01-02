"""The thinking steps for one page, in order. A finished step is saved and never done twice.

No step knows about the screen or the report: run.py does that. plan.py walks the same steps to count AI calls.
"""
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel

from app.models import Attempt, Bilingual, Block, Fix, Kind, Question
from app.pipeline.check_exam import check_exam
from app.pipeline.describe import describe_again, describe_figures, figures_of
from app.pipeline.exam_rules import why_too_weak
from app.pipeline.grade import percent
from app.pipeline.heard import build_heard
from app.pipeline.listen import listen
from app.pipeline.read_page import read_page
from app.pipeline.write_exam import write_exam

Result = TypeVar("Result")


class Saved(BaseModel):
    """What is finished so far. None = not done yet."""
    page: str = ""                               # which page this belongs to, so steps never mix
    rules: str = ""                              # which Describer rules the descriptions below were made with
    blocks: list[Block] | None = None
    written: list[Question] | None = None
    exam: list[Question] | None = None
    before: dict[str, Attempt] | None = None
    first_fixes: list[Fix] | None = None
    first_after: dict[str, Attempt] | None = None
    second_fixes: list[Fix] | None = None        # only the figures that were described again
    second_after: dict[str, Attempt] | None = None


class Work:
    def __init__(self, image: bytes, language: str, class_level: int, saved: Saved | None = None,
                 save: Callable[[Saved], None] = lambda saved: None):
        self.image, self.language, self.class_level = image, language, class_level
        self.saved, self._save = saved or Saved(), save

    def _once(self, name: str, make: Callable[[], Result]) -> Result:
        if getattr(self.saved, name) is None:
            setattr(self.saved, name, make())
            self._save(self.saved)
        return getattr(self.saved, name)

    def blocks(self) -> list[Block]:
        return self._once("blocks", lambda: read_page(self.image, self.language))

    def written(self) -> list[Question]:
        return self._once("written", lambda: write_exam(self.image, self.blocks(), self.language))

    def exam(self) -> list[Question]:
        return self._once("exam", lambda: check_exam(self.image, self.blocks(), self.written(), self.language))

    def weak(self) -> str | None:
        """Why this exam may not be used, or None."""
        return why_too_weak(self.exam(), self.blocks())

    def before(self) -> dict[str, Attempt]:
        return self._once("before", lambda: self._listen([]))

    def first_fixes(self) -> list[Fix]:
        return self._once("first_fixes", lambda: describe_figures(self.image, self.blocks(), self.language, self.class_level))

    def first_after(self) -> dict[str, Attempt]:
        return self._once("first_after", lambda: self._listen(self.first_fixes()))

    def still_missing(self) -> dict[str, set[Kind]]:
        """Figure id -> the kinds of its questions that still fail after the first description. Nothing else leaves here."""
        figures = {figure.id for figure in figures_of(self.blocks())}
        attempts, missing = self.first_after(), {}
        for question in self._kept():
            if question.about in figures and not attempts[question.id].passed:
                missing.setdefault(question.about, set()).add(question.kind)
        return missing

    def second_fixes(self) -> list[Fix]:
        def make():
            last = {fix.block_id: fix for fix in self.first_fixes()}
            return [describe_again(self.image, self.blocks(), self.language, self.class_level, last[id], kinds)
                    for id, kinds in self.still_missing().items()]
        return self._once("second_fixes", make)

    def second_after(self) -> dict[str, Attempt]:
        return self._once("second_after", lambda: self._listen(self._with_second()))

    def retry_helped(self) -> bool:
        return percent(list(self.second_after().values())) > percent(list(self.first_after().values()))

    def result(self) -> tuple[list[Fix], dict[str, Attempt]]:
        """The descriptions to use and how the Listener did with them. A retry that did not help is not used."""
        if not self.still_missing():
            return self.first_fixes(), self.first_after()
        if self.retry_helped():
            return self._with_second(), self.second_after()
        again = self.still_missing()
        return ([fix.model_copy(update={"tries": 2}) if fix.block_id in again else fix for fix in self.first_fixes()],
                self.first_after())

    def _with_second(self) -> list[Fix]:
        second = {fix.block_id: fix for fix in self.second_fixes()}
        return [second.get(fix.block_id, fix) for fix in self.first_fixes()]

    def _kept(self) -> list[Question]:
        return [question for question in self.exam() if question.kept]

    def _listen(self, fixes: list[Fix]) -> dict[str, Attempt]:
        return listen(self.heard(fixes).text, self._kept(), self.language)

    def heard(self, fixes: list[Fix]) -> Bilingual:
        return build_heard(self.blocks(), {fix.block_id: fix.description for fix in fixes}, self.language).content
