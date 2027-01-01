"""Job: Examiner. Writes multiple-choice questions from the full page. Sees the page."""
import json
import random
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.ai import gemini
from app.ai.common import AIError
from app.ai.languages import get_language
from app.models import Bilingual, Block, Kind, Question

LETTERS = "ABCD"
FIRST_ROUND = (10, 12)   # fewest and most questions
EXTRA_ROUND = (6, 8)
NEED_FIGURE = 7
NEED_TEXT = 1

PROMPT = """You write an exam about one page of a school textbook for Class 8 students. The page is in {language}.
You see the page. These are its blocks:
{blocks}

Write {fewest} to {most} multiple-choice questions.

Which questions:
- {mix}
- If the page itself prints multiple-choice questions with four options, use those first, word for word, with written_by "book".
  Every other question has written_by "ai".
- Every question tests a different fact. Two questions test the same fact if a student who knows the answer to one
  also knows the answer to the other, even if the words are different or the question is turned around.
- A question needs a figure only if the printed text does not give the answer. Read all the text blocks above first.
  If they give the answer, "about" is that text block and "kind" is "text".
- Ask about what THIS figure shows, never about general science.
- Ask what the figure MEANS. For a graph: the value at a point, who or what was ahead at a certain time, when something
  stopped or changed, and for how long.
- Never ask how a line is drawn: not dashed, dotted, thick or thin, and not its colour. Do not use these words in the
  options either, and do not ask which kind of line stands for whom. Such questions are thrown away.
- At most one question in the whole exam may be about the scale of an axis.
- {main_result}
- Apart from that one, a student who has not seen this page must not be able to work out the answer from common sense,
  from a well-known story, or from the other questions.
- Every answer must be clearly readable from the figure or the text. Only ask for a number if the axis labels or the
  printed labels make it clear. If a point sits between two grid lines or two numbers on an axis, do not ask for its
  exact value. Textbooks have printing mistakes: if a label or an axis looks wrong or is hard to read, do not ask about it.
- Name the exact part you mean. If a line has several parts that behave differently, ask about one part, not the whole line.
- Spread the kinds: "number" (read a value), "comparison" (compare two things), "shape" (what a part does: rises, falls, stays flat, gets steeper),
  "label" (what a label or sign stands for), "position" (where something is), "text" (answered by the printed text).

How to write them:
- Exactly 4 options, one clearly right, the other three wrong but believable. All four have a similar length.
- Never "all of the above" or "none of the above".
- "text" is in {language}, with short sentences and words a Class 8 student knows. "en" says the same in simple English.
- "answer" is the letter of the right option: A is the first option, D is the last.
- "about" is the id of the one block the student needs for the answer.{earlier}"""

EARLIER = """

These questions were already asked, with their right answers. Do not repeat any of them, not even in other words, turned
around or with other options. Every new question must test a fact that is not in this list.
Some were dropped: "guessable" means a student got it right without the lesson, "unclear" means a person who sees the page
did not reach your answer, "repeat" means it tested the same fact as another question,
"drawing" means it asked how a line is drawn. Avoid all of these problems.
{questions}"""


class Words(BaseModel):
    text: str = Field(min_length=1)
    en: str = Field(min_length=1)


class WrittenQuestion(BaseModel):
    ask: Words
    options: list[Words] = Field(min_length=4, max_length=4)
    answer: Literal["A", "B", "C", "D"]
    about: str
    kind: Kind
    written_by: Literal["book", "ai"]

    @model_validator(mode="after")
    def options_are_fair(self):
        if len({option.text.strip() for option in self.options}) < 4:
            raise ValueError("two options are the same")
        if self.written_by == "ai" and any("of the above" in option.en.lower() for option in self.options):
            raise ValueError('"of the above" is not allowed as an option')
        return self


def write_exam(image: bytes, blocks: list[Block], language: str, earlier: list[Question] | None = None) -> list[Question]:
    """earlier = all questions already asked, the dropped ones too. Then this is the extra round, and the ids carry on."""
    figures = {block.id for block in blocks if block.type == "figure"}
    if not figures:
        raise AIError("There is no figure on this page, so there is nothing to test. Choose a page with a figure.")
    fewest, most = EXTRA_ROUND if earlier else FIRST_ROUND
    mix = ("Every question must need a figure." if earlier else
           f"At least {NEED_FIGURE} must need a figure. At least {NEED_TEXT} must be answerable from the printed text alone.")
    main_result = ("If no earlier question asks about the main result of the lesson, include one that does." if earlier else
                   "Include exactly one question about the main result of the lesson, for example how it ended.")
    prompt = PROMPT.format(
        main_result=main_result,
        language=get_language(language).english_name, fewest=fewest, most=most, mix=mix,
        blocks="\n".join(as_line(id=block.id, type=block.type, **block.content.model_dump()) for block in blocks),
        earlier=EARLIER.format(questions="\n".join(
            as_line(question=q.ask.en, answer=q.options[q.answer].en, dropped=q.dropped_because or "no") for q in earlier)) if earlier else "")

    written = gemini.ask(prompt, image, schema=_answer_schema(blocks, figures, fewest, most, bool(earlier)),
                         eyes_only=True).questions
    first_id = len(earlier or []) + 1
    return [_to_question(f"q{number}", question) for number, question in enumerate(written, start=first_id)]


def _answer_schema(blocks: list[Block], figures: set[str], fewest: int, most: int, only_figures: bool) -> type[BaseModel]:
    """The rules we can count are checked here, so a wrong exam is sent back once with the reason."""
    ids = {block.id for block in blocks}

    class ExaminerAnswer(BaseModel):
        questions: list[WrittenQuestion]

        @model_validator(mode="after")
        def exam_follows_the_rules(self):
            asked = len(self.questions)
            about_figures = sum(question.about in figures for question in self.questions)
            unknown = {question.about for question in self.questions} - ids
            if not fewest <= asked <= most:
                raise ValueError(f"there are {asked} questions, but there must be {fewest} to {most}")
            if unknown:
                raise ValueError(f"these blocks do not exist: {', '.join(sorted(unknown))}")
            if only_figures and about_figures < asked:
                raise ValueError("every question must be about a figure block")
            if not only_figures and about_figures < NEED_FIGURE:
                raise ValueError(f"only {about_figures} questions are about a figure block, at least {NEED_FIGURE} must be")
            if not only_figures and asked - about_figures < NEED_TEXT:
                raise ValueError(f"at least {NEED_TEXT} question must be about a block that is not a figure")
            return self

    return ExaminerAnswer


def _to_question(new_id: str, written: WrittenQuestion) -> Question:
    order = list(range(4))
    if written.written_by == "ai":
        # Models like to put the right answer in the same place. Mixed the same way every time, so saved answers still fit.
        random.Random(written.ask.text).shuffle(order)
    return Question(
        id=new_id, ask=Bilingual(**written.ask.model_dump()),
        options=[Bilingual(**written.options[place].model_dump()) for place in order],
        answer=order.index(LETTERS.index(written.answer)),
        about=written.about, kind=written.kind, written_by=written.written_by,
        kept=True,  # until check_exam.py says otherwise
    )


def as_line(**parts) -> str:
    return json.dumps(parts, ensure_ascii=False)
