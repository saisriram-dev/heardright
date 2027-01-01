"""Plain code for all scores. The same maths as Report.numbers_must_add_up in models.py."""
from app.models import Attempt, Question, Scores


def percent(attempts: list[Attempt]) -> int:
    """0 to 100: how many of these questions were passed."""
    if not attempts:
        raise ValueError("No question was answered, so there is no score.")
    return round(100 * sum(attempt.passed for attempt in attempts) / len(attempts))


def grade(exam: list[Question]) -> Scores:
    """exam = every question, the dropped ones too. Every kept question needs a "before".

    "after" stays None until every kept question has one: half a test is not a score.
    """
    kept = [question for question in exam if question.kept]
    before = [question.before for question in kept if question.before]
    after = [question.after for question in kept if question.after]
    if len(before) < len(kept):
        raise ValueError("Some kept questions have no answer from before, so there is no score.")
    return Scores(
        asked=len(exam), kept=len(kept),
        dropped_guessable=sum(question.dropped_because == "guessable" for question in exam),
        dropped_unclear=sum(question.dropped_because == "unclear" for question in exam),
        before=percent(before),
        after=percent(after) if len(after) == len(kept) else None,
    )
