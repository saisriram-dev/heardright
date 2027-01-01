"""Counts what this run really used: requests sent to each model, and which model answered which job."""
from collections import Counter
from typing import NamedTuple


class Answered(NamedTuple):
    schema: str    # each job has its own schema, so this says which job it was
    model: str
    saved: bool    # True = came from data/cache, no new call


requests: Counter[str] = Counter()   # model name -> requests sent, retries included
answers: list[Answered] = []


def reset() -> None:
    requests.clear()
    answers.clear()
