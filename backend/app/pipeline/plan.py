"""Counts the most new AI calls that a page can still need. Looks only at saved answers and never calls an AI."""
from collections.abc import Callable
from contextlib import contextmanager
from typing import NamedTuple

from app.ai import calls, speech
from app.ai.cache import NotSaved
from app.ai.common import EYES_RETRY_WAITS, RETRY_WAITS
from app.pipeline.check_exam import GUESSES
from app.pipeline.describe import MOST_CHARACTERS, figures_of
from app.pipeline.listen import VOTES
from app.pipeline.work import Work
from app.settings import settings

# For a page that the Reader has not read yet. If it turns out to have more, the run stops and asks again.
GUESSED_FIGURES = 3
GUESSED_CHARACTERS = 6000

# One Sarvam call can be sent again: when the service is busy, and once more when the answer has the wrong shape.
MOST_SENDS = len(RETRY_WAITS) + 1
MOST_SENDS_WITH_SHAPE = 2 * MOST_SENDS


def most_eyes_sends(eyes: int) -> int:
    """"eyes" has stricter limits: few retries for one call, and a limit for the whole run."""
    return min(eyes * (len(EYES_RETRY_WAITS) + 1), calls.MOST_EYES_PER_RUN)


class Most(NamedTuple):
    eyes: int    # Gemini or Claude
    text: int    # Sarvam: Guesser and Listener
    voice: int   # Sarvam: speech


@contextmanager
def only_saved():
    """Inside this, an answer that is not saved raises NotSaved instead of calling an AI."""
    usual, so_far = settings.cache_only, calls.answers[:]
    settings.cache_only = True
    try:
        yield
    finally:
        settings.cache_only = usual
        calls.answers[:] = so_far


def most_calls(work: Work) -> Most:
    work = Work(work.image, work.language, work.class_level, work.saved.model_copy(deep=True))  # a copy: nothing is written
    with only_saved():
        blocks, eyes = _try(work.blocks, 1, "ReaderAnswer")
        if blocks is None:
            return Most(eyes=1 + 4 + 2 * GUESSED_FIGURES, text=2 * GUESSES + 3 * VOTES,
                        voice=_pieces(GUESSED_CHARACTERS) + _pieces(GUESSED_CHARACTERS + GUESSED_FIGURES * MOST_CHARACTERS))

        # Examiner, Sighted checker and Guesser: twice at most.
        start = len(calls.answers)
        exam, exam_eyes = _try(work.exam, 4, "ExaminerAnswer", "SightedCheckerAnswer")
        if exam is not None and work.weak():
            return Most(0, 0, 0)
        text = 0 if exam is not None else 2 * GUESSES - _saved_since(start, "GuesserAnswer")
        eyes += exam_eyes

        figures = len(figures_of(blocks))
        first, left = _try(work.first_fixes, figures, "DescriberAnswer")
        eyes += left
        _, left = _try(work.before, VOTES, "ListenerAnswer")
        text += left
        after, left = _try(work.first_after, VOTES, "ListenerAnswer") if first is not None else (None, VOTES)
        text += left

        finished = False
        if after is None:
            eyes, text = eyes + figures, text + VOTES
        elif not work.still_missing():
            finished = True
        else:
            second, left = _try(work.second_fixes, len(work.still_missing()), "DescriberAnswer")
            eyes += left
            last, left = _try(work.second_after, VOTES, "ListenerAnswer") if second is not None else (None, VOTES)
            text += left
            finished = last is not None

        before_text = work.heard([]).text
        voice = speech.pieces_to_pay(before_text, work.language)
        voice += (speech.pieces_to_pay(work.heard(work.result()[0]).text, work.language) if finished
                  else _pieces(len(before_text) + figures * MOST_CHARACTERS))
        return Most(eyes, text, voice)


def _try(step: Callable, most: int, *jobs: str):
    """The result of the step and 0, or None and how many of its calls are not saved yet."""
    start = len(calls.answers)
    try:
        return step(), 0
    except NotSaved:
        return None, most - _saved_since(start, *jobs)


def _saved_since(start: int, *jobs: str) -> int:
    return sum(answer.schema in jobs for answer in calls.answers[start:])


def _pieces(characters: int) -> int:
    """The most pieces that speech.split_text can make. Any two neighbours are together longer than one limit."""
    if characters <= speech.MAX_CHARACTERS:
        return 1
    return 2 * characters // speech.MAX_CHARACTERS + 1
