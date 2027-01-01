"""HeardRight shared data shapes. Copy to backend/app/models.py and do not rename fields.
The frontend is built against exactly these names."""
from __future__ import annotations
from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, computed_field, model_validator

Kind = Literal["number", "comparison", "shape", "label", "position", "text"]
BlockType = Literal["text", "figure", "table", "question"]
DropReason = Literal["guessable", "unclear", "repeat", "drawing"]


class Bilingual(BaseModel):
    """text = the lesson's own language. en = English for judges and teachers."""
    text: str
    en: str = ""


class Source(BaseModel):
    title: str
    url: str = ""
    licence: str = ""
    credit: str = ""
    page: int = 1


class Learner(BaseModel):
    id: str = "blind_screen_reader"
    name: str = "Blind student using a screen reader"
    barrier: str = "Figures with no spoken description"


class Block(BaseModel):
    id: str                                  # b1, b2, ...
    type: BlockType
    order: int
    box: tuple[float, float, float, float]   # x0, y0, x1, y1, each 0 to 1 of the page
    content: Bilingual                       # figure: what it is, in a few words
    existing_alt: Optional[str] = None       # description already in the file, if any


class Attempt(BaseModel):
    choices: list[int]                       # one per vote. 0-3 = option, 4 = "the lesson doesn't say"
    passed: bool


class Question(BaseModel):
    id: str                                  # q1, q2, ...
    ask: Bilingual
    options: list[Bilingual] = Field(min_length=4, max_length=4)
    answer: int = Field(ge=0, le=3)
    about: str                               # block id this question depends on
    kind: Kind
    written_by: Literal["book", "ai"]
    kept: bool
    dropped_because: Optional[DropReason] = None
    before: Optional[Attempt] = None
    after: Optional[Attempt] = None


class Heard(BaseModel):
    """Exactly what reaches the learner's ears."""
    content: Bilingual
    audio_url: Optional[str] = None
    seconds: Optional[float] = None


class Fix(BaseModel):
    block_id: str
    description: Bilingual
    words: int
    tries: int = 1
    state: Literal["proposed", "approved", "edited"] = "proposed"


class Scores(BaseModel):
    asked: int
    kept: int
    dropped_guessable: int
    dropped_unclear: int
    before: int                              # 0 to 100
    after: Optional[int] = None


class HumanArm(BaseModel):
    people: int
    correct: int
    total: int

    @computed_field
    @property
    def score(self) -> int:
        return round(100 * self.correct / self.total) if self.total else 0


class HumanResult(BaseModel):
    before: HumanArm
    after: HumanArm
    note: str = "Adults, audio only. Sighted people are a stand-in, not a replacement, for blind students."


class Report(BaseModel):
    id: str
    is_sample: bool = False                  # True = hand-made example. UI must show a banner.
    created_at: datetime
    language: str                            # te, hi, ta ... always from languages.py
    same_page_in: dict[str, str] = {}        # {"hi": "clix-hare-tortoise-hi"}: this page in other languages
    class_level: int
    learner: Learner = Learner()
    source: Source
    page_image_url: str
    pass_mark: int = 80
    blocks: list[Block]
    exam: list[Question]
    heard_before: Heard
    heard_after: Optional[Heard] = None
    fixes: list[Fix] = []
    scores: Scores
    human: Optional[HumanResult] = None
    models_used: dict[str, str] = {}

    @computed_field
    @property
    def status_before(self) -> Literal["pass", "fail"]:
        return "pass" if self.scores.before >= self.pass_mark else "fail"

    @computed_field
    @property
    def status_after(self) -> Optional[Literal["pass", "fail"]]:
        if self.scores.after is None:
            return None
        return "pass" if self.scores.after >= self.pass_mark else "fail"

    @model_validator(mode="after")
    def numbers_must_add_up(self):
        kept = [q for q in self.exam if q.kept]
        s = self.scores
        ids = {b.id for b in self.blocks}
        assert s.asked == len(self.exam), "asked is wrong"
        assert s.kept == len(kept), "kept is wrong"
        assert s.dropped_guessable == sum(q.dropped_because == "guessable" for q in self.exam)
        assert s.dropped_unclear == sum(q.dropped_because == "unclear" for q in self.exam)
        assert all(q.about in ids for q in self.exam), "question points at a missing block"
        assert all(f.block_id in ids for f in self.fixes), "fix points at a missing block"
        if kept:
            assert s.before == round(100 * sum(q.before.passed for q in kept) / len(kept)), "before is wrong"
            if s.after is not None:
                assert s.after == round(100 * sum(q.after.passed for q in kept) / len(kept)), "after is wrong"
        return self


StepName = Literal["read_page", "write_exam", "check_exam", "listen_before", "describe", "listen_after", "speak"]


class Step(BaseModel):
    name: StepName
    state: Literal["waiting", "running", "done", "failed"] = "waiting"
    detail: str = ""                         # one plain sentence for the screen


class Run(BaseModel):
    id: str
    state: Literal["queued", "running", "done", "failed"] = "queued"
    steps: list[Step]
    report_id: Optional[str] = None
    error: Optional[str] = None              # plain words: what went wrong, what to do


class RetestRequest(BaseModel):
    block_id: str
    description: str                         # the edited (or sabotaged) description
    keep: bool = False                       # False = just try it, do not save


class RetestResult(BaseModel):
    score: int
    broken: list[str]                        # question ids that passed before this edit and fail now
    repaired: list[str]
    attempts: dict[str, Attempt]


class Stats(BaseModel):
    """Real numbers only. null means not measured yet: the UI must say so, never invent."""
    pages_tested: int = 0
    avg_before: Optional[int] = None
    avg_after: Optional[int] = None
    planted_mistakes: Optional[int] = None
    planted_caught: Optional[int] = None
    human: Optional[HumanResult] = None
