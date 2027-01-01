"""Counts what this run really used: requests sent to each model, and which model answered which job.

Also stops a run that sends too many requests to "eyes".
"""
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from typing import NamedTuple

from app.ai.common import AIError

MOST_EYES_PER_RUN = 12   # every request counts, the failed ones too


class Answered(NamedTuple):
    schema: str    # each job has its own schema, so this says which job it was
    model: str
    saved: bool    # True = came from data/cache, no new call


requests: Counter[str] = Counter()   # model name -> requests sent, retries included
answers: list[Answered] = []


class TooManyRequests(AIError):
    """This run may not send anything more to "eyes"."""


# The server does two runs at the same time, so each run has its own list.
# A script that never calls one_run() is one run from its start to its end.
_eyes_sent: ContextVar[list[str]] = ContextVar("eyes_sent", default=[])


@contextmanager
def one_run():
    """Everything inside this is one run with its own limit."""
    token = _eyes_sent.set([])
    try:
        yield
    finally:
        _eyes_sent.reset(token)


def count_eyes(model: str) -> None:
    """Call this before every request to "eyes"."""
    sent = _eyes_sent.get()
    if len(sent) >= MOST_EYES_PER_RUN:
        raise TooManyRequests(f'Stopped: one run may send at most {MOST_EYES_PER_RUN} requests to "eyes" ({model}), '
                              "and this run has sent them all.")
    sent.append(model)


def reset() -> None:
    requests.clear()
    answers.clear()
    _eyes_sent.get().clear()
