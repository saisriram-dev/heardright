"""Job: Describer. Writes what one figure says, in the lesson's language. Uses "eyes" only, never "fast".

It never gets the exam: there is no way to pass questions in. Exercises printed on the page itself are painted white
and left out of the text, because the Examiner may use them word for word.
The kill test and the real run both use this file with the same words, so they share the same saved answers.
"""
import hashlib
import json

from pydantic import BaseModel, Field, field_validator

from app.ai import eyes
from app.ai.common import AIError
from app.ai.languages import get_language
from app.models import Bilingual, Block, Fix, Kind
from app.pipeline.page_image import cut_out, hide_areas

WORD_LIMIT = 120        # the Describer is told to stay under this
MOST_WORDS = 130        # an answer with more words than this is sent back
MOST_CHARACTERS = 1200  # so we know the most that the voice can cost
MOST_HIDDEN = 0.05      # how much of a figure may be painted over before we stop
AROUND = 3              # text blocks before the figure, and as many after it
CLOSE_UP = 1200         # pixels on the longer side

PROMPT = """You describe one figure from a {language} school textbook, for a Class {class_level} student who cannot see it.
You get two pictures. The first is the whole page. The second is a close-up of the figure: read the small labels there.
The student also hears the printed text of the page, so describe only the figure.

The figure ("box" is x0, y0, x1, y1 on the page, each from 0 to 1):
{figure}

The printed text around it:
{around}

Say these things, in this order. Skip what this figure does not have:
1. What kind of figure it is.
2. What the axes or the parts are, with units.
3. What each line or part does, from its start to its end. Finish one before you begin the next.
   For each part of a line, say where it starts and where it ends, and how long it lasts when that can be read.
4. Every label printed in the figure and what it marks, with its value if it can be read.
   Say a label when you come to the thing it marks, and do not repeat it later.
5. Where they meet, or how they differ. If parts rise or fall at clearly different rates, say which is steepest.
6. Any other key values that are clearly marked, with their units.

How to say it:
- Talk the way a friendly teacher talks to a Class {class_level} student today: everyday spoken {language}, never old or
  bookish words.
- If students normally use the English word, such as graph, line, point, speed or flat, use that word, written in the
  script of {language}.
- If the printed page has its own word for an important thing, say that word once next to the everyday word.
- Short sentences that are easy to follow by ear. Fewer than {words} words in all.
- Say directions in words, such as up, down, left, right, flat.
- Name a line or part by what it stands for, not by how it is drawn. Do not mention a colour unless the printed text above does.
- Never say "as you can see", "look at" or anything like it.
- Describe what is drawn. Labels, starts, ends, how long a part lasts and which part is steepest are facts drawn in the
  figure, so saying them is not teaching or drawing conclusions.
- Apart from those facts, do not teach, explain or draw conclusions, and add nothing that is not in the figure.
- Never guess. If a label cannot be read, or looks like a printing mistake, say so.
- Empty white areas on the page mean nothing. Do not mention them.
"text" is in {language}. "en" says exactly the same in simple English."""

AGAIN = """

You described this figure before:
{last}
A student who only heard that did not get enough from it. What was missing:
{missing}
Look at the figure again and write a better description that has these things. Every rule above still counts."""

# All that the Describer may ever learn from a failed exam: the KIND of thing that is missing, in these fixed words.
MISSING: dict[Kind, str] = {
    "number": "values are missing, or not clear",
    "comparison": "how the parts compare with each other is missing, or not clear",
    "shape": "what each line or part does, and in which order, is missing, or not clear",
    "label": "what the labels or signs stand for is missing, or not clear",
    "position": "where things are is missing, or not clear",
    "text": "words printed in the figure are missing, or not clear",
}


# Changes when the words above change, so an unfinished run never carries on with descriptions made under older rules.
RULES = hashlib.sha256(json.dumps([PROMPT, AGAIN, MISSING]).encode()).hexdigest()


class DescriberAnswer(BaseModel):
    text: str = Field(min_length=1, max_length=MOST_CHARACTERS)
    en: str = Field(min_length=1)

    @field_validator("text")
    @classmethod
    def short_enough(cls, text: str) -> str:
        words = len(text.split())
        if not words:
            raise ValueError("the description is empty")
        if words > MOST_WORDS:
            raise ValueError(f"the description has {words} words, but it must have fewer than {WORD_LIMIT}")
        return text


def describe_figures(image: bytes, blocks: list[Block], language: str, class_level: int) -> list[Fix]:
    """The first try: one "eyes" call for each figure. Every description is "proposed" until a person approves it."""
    figures = figures_of(blocks)
    for figure in figures:
        _stop_if_covered(figure, blocks)  # before the first call, so nothing is paid for a page we cannot finish
    return [_describe(image, blocks, figure, language, class_level) for figure in figures]


def describe_again(image: bytes, blocks: list[Block], language: str, class_level: int,
                   last: Fix, missing: set[Kind]) -> Fix:
    """The one retry for one figure. missing = only the kinds of the failed questions, never the questions."""
    figure = next(block for block in figures_of(blocks) if block.id == last.block_id)
    _stop_if_covered(figure, blocks)
    hint = AGAIN.format(last=json.dumps(last.description.model_dump(), ensure_ascii=False),
                        missing="\n".join(f"- {words}" for kind, words in MISSING.items() if kind in missing))
    return _describe(image, blocks, figure, language, class_level, hint).model_copy(update={"tries": 2})


def figures_of(blocks: list[Block]) -> list[Block]:
    return [block for block in blocks if block.type == "figure"]


def _describe(image: bytes, blocks: list[Block], figure: Block, language: str, class_level: int, hint: str = "") -> Fix:
    prompt = PROMPT.format(
        language=get_language(language).english_name, class_level=class_level, words=WORD_LIMIT,
        figure=json.dumps({"what": figure.content.en, "box": figure.box}, ensure_ascii=False),
        around="\n".join(_text_around(blocks, figure)) or "(none)") + hint
    page = hide_areas(image, [block.box for block in blocks if block.type == "question"])
    answer = eyes.ask(prompt, page, close_up=cut_out(page, figure.box, CLOSE_UP), schema=DescriberAnswer)
    return Fix(block_id=figure.id, description=Bilingual(text=answer.text, en=answer.en), words=len(answer.text.split()))


def _text_around(blocks: list[Block], figure: Block) -> list[str]:
    """Never a printed question."""
    texts = sorted((block for block in blocks if block.type in ("text", "table")), key=lambda block: block.order)
    before = [block.content.text for block in texts if block.order < figure.order]
    after = [block.content.text for block in texts if block.order > figure.order]
    return before[-AROUND:] + after[:AROUND]


def _stop_if_covered(figure: Block, blocks: list[Block]) -> None:
    if any(block.type == "question" and _covered(figure, block) > MOST_HIDDEN for block in blocks):
        raise AIError(f"A printed question lies on top of figure {figure.id}, so the Describer cannot see the figure "
                      "without seeing the question. Choose another page.")


def _covered(figure: Block, other: Block) -> float:
    """How much of the figure lies under the other block, from 0 to 1."""
    ax0, ay0, ax1, ay1 = figure.box
    bx0, by0, bx1, by1 = other.box
    width, height = min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)
    size = (ax1 - ax0) * (ay1 - ay0)
    return width * height / size if width > 0 and height > 0 and size > 0 else 0.0
