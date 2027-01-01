"""Job: Describer. Writes what each figure says, in the lesson's language. Uses "eyes" only, never "fast".

It never gets the exam: there is no way to pass questions in. Exercises printed on the page itself are painted white
first, because the Examiner may use them word for word.
"""
import json

from pydantic import create_model

from app.ai import gemini
from app.ai.common import AIError
from app.ai.languages import get_language
from app.models import Bilingual, Block, Fix
from app.pipeline.page_image import hide_areas
from app.pipeline.write_exam import Words

MOST_WORDS = 120
MOST_HIDDEN = 0.05  # how much of a figure may be painted over before we stop

PROMPT = """You describe the figures on one page of a {language} school textbook, for a Class 8 student who cannot see them.
The student hears the printed text of the page too, so describe only the figures.

The figures ("box" is x0, y0, x1, y1, each from 0 to 1 of the page):
{figures}

For every figure:
- First say what kind of figure it is and what it is about.
- Then say what a student who sees it can read from it. For a graph: the axes and units, what each line stands for, and how
  each part of it goes, with the values and points that are clearly marked. For a drawing or diagram: the parts, their labels,
  where they are and how they are connected.
- Say only what is really there. If something is hard to read, leave it out. Never guess a value.
- "text" is in {language}, in short sentences that are easy to follow by ear, at most {most_words} words.
  "en" says the same in simple English.
Empty white areas on the page mean nothing. Do not mention them."""


def describe_figures(image: bytes, blocks: list[Block], language: str) -> list[Fix]:
    """One "eyes" call for all figures on the page. Every description starts as "proposed": a person must approve it."""
    figures = [block for block in blocks if block.type == "figure"]
    if not figures:
        return []
    printed_questions = [block for block in blocks if block.type == "question"]
    for figure in figures:
        if any(_covered(figure, question) > MOST_HIDDEN for question in printed_questions):
            raise AIError(f"A printed question lies on top of figure {figure.id}, so the Describer cannot see the figure "
                          "without seeing the question. Choose another page.")
    prompt = PROMPT.format(
        language=get_language(language).english_name, most_words=MOST_WORDS,
        figures="\n".join(json.dumps({"id": figure.id, "what": figure.content.en, "box": figure.box}, ensure_ascii=False)
                          for figure in figures))
    sheet = create_model("DescriberAnswer", **{figure.id: (Words, ...) for figure in figures})
    answer = gemini.ask(prompt, hide_areas(image, [block.box for block in printed_questions]), schema=sheet, eyes_only=True)
    found = {figure.id: Bilingual(**getattr(answer, figure.id).model_dump()) for figure in figures}
    return [Fix(block_id=id, description=words, words=len(words.text.split())) for id, words in found.items()]


def _covered(figure: Block, other: Block) -> float:
    """How much of the figure lies under the other block, from 0 to 1."""
    ax0, ay0, ax1, ay1 = figure.box
    bx0, by0, bx1, by1 = other.box
    width, height = min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)
    size = (ax1 - ax0) * (ay1 - ay0)
    return width * height / size if width > 0 and height > 0 and size > 0 else 0.0
