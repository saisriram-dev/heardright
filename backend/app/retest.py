"""Tries an edited description: only the Listener, and only the questions about that figure."""
from app.models import Bilingual, Fix, Heard, Question, Report, RetestResult
from app.pipeline.describe import MOST_CHARACTERS
from app.pipeline.grade import grade
from app.pipeline.heard import build_heard
from app.pipeline.listen import listen


class CannotRetest(Exception):
    """The message is in plain words and safe to show."""


def retest(report: Report, block_id: str, description: str) -> RetestResult:
    """score = the score of the whole lesson with this description. Saves nothing."""
    words = description.strip()
    if not any(block.id == block_id and block.type == "figure" for block in report.blocks):
        raise CannotRetest(f"There is no figure called {block_id} in this report.")
    if not words:
        raise CannotRetest("The description is empty. Please write a few words.")
    if len(words) > MOST_CHARACTERS:
        raise CannotRetest(f"This description has {len(words)} letters. The limit is {MOST_CHARACTERS}.")
    if report.scores.after is None:
        raise CannotRetest("This lesson has no score with descriptions yet, so there is nothing to compare with.")

    questions = [question for question in report.exam if question.kept and question.about == block_id]
    heard = _heard(report, _with(report.fixes, block_id, words))
    attempts = listen(heard.text, questions, report.language) if questions else {}
    passed_before = {question.id: question.after.passed for question in questions}
    return RetestResult(
        score=grade(_answered(report.exam, attempts)).after,
        broken=[id for id, now in attempts.items() if passed_before[id] and not now.passed],
        repaired=[id for id, now in attempts.items() if now.passed and not passed_before[id]],
        attempts=attempts)


def keep(report: Report, block_id: str, description: str, result: RetestResult) -> Report:
    """The report with this description in it. A person wrote it, so its state is "edited"."""
    fixes = _with(report.fixes, block_id, description.strip())
    exam = _answered(report.exam, result.attempts)
    heard = _heard(report, fixes)
    same_words = report.heard_after is not None and report.heard_after.content.text == heard.text
    # The old sound says the old words. New sound costs money, and a retest may only use the Listener.
    return Report.model_validate({**report.model_dump(), "fixes": [fix.model_dump() for fix in fixes],
                                  "exam": [question.model_dump() for question in exam], "scores": grade(exam).model_dump(),
                                  "heard_after": (report.heard_after if same_words else Heard(content=heard)).model_dump()})


def _with(fixes: list[Fix], block_id: str, words: str) -> list[Fix]:
    old = next((fix for fix in fixes if fix.block_id == block_id), None)
    if old and old.description.text == words:
        return fixes
    # Nobody translated the new words, and the old English would now be wrong, so the English stays empty.
    new = Fix(block_id=block_id, description=Bilingual(text=words), words=len(words.split()),
              tries=old.tries if old else 1, state="edited")
    return [new if fix is old else fix for fix in fixes] if old else [*fixes, new]


def _heard(report: Report, fixes: list[Fix]) -> Bilingual:
    return build_heard(report.blocks, {fix.block_id: fix.description for fix in fixes}, report.language).content


def _answered(exam: list[Question], attempts) -> list[Question]:
    return [question.model_copy(update={"after": attempts.get(question.id, question.after)}) for question in exam]
