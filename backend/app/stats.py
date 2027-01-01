"""The numbers for GET /api/stats. They come only from files in eval/results/, which the eval scripts write:

pages.json    {"pages": [{"page": 83, "language": "te", "before": 10, "after": 90}]}
planted.json  {"planted": 20, "caught": 18}
human.json    a HumanResult from models.py

No file = null. Nothing here ever makes up a number.
"""
import logging
from typing import TypeVar

from pydantic import BaseModel, Field, ValidationError

from app.models import HumanResult, Stats
from app.settings import BACKEND_DIR

log = logging.getLogger("heardright.stats")
RESULTS_DIR = BACKEND_DIR / "eval" / "results"
File = TypeVar("File", bound=BaseModel)
Percent = Field(ge=0, le=100)


class PageScore(BaseModel):
    page: int
    language: str
    before: int = Percent
    after: int = Percent


class Pages(BaseModel):
    pages: list[PageScore]


class Planted(BaseModel):
    planted: int = Field(ge=1)
    caught: int = Field(ge=0)


def read_stats() -> Stats:
    stats = Stats()
    if (found := _read("pages.json", Pages)) and found.pages:
        stats.pages_tested = len(found.pages)
        stats.avg_before = round(sum(page.before for page in found.pages) / len(found.pages))
        stats.avg_after = round(sum(page.after for page in found.pages) / len(found.pages))
    if planted := _read("planted.json", Planted):
        stats.planted_mistakes, stats.planted_caught = planted.planted, planted.caught
    human = _read("human.json", HumanResult)
    if human and human.before.total and human.after.total:
        stats.human = human
    return stats


def _read(name: str, shape: type[File]) -> File | None:
    path = RESULTS_DIR / name
    if not path.is_file():
        return None
    try:
        return shape.model_validate_json(path.read_text(encoding="utf-8-sig"))
    except ValidationError as error:
        log.error("eval/results/%s is not in the right shape, so its numbers are not shown: %s", name, error)
        return None
