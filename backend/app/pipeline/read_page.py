"""Job: Reader. Turns a page picture into blocks in reading order. Sees the page.

Boxes: https://ai.google.dev/gemini-api/docs/image-understanding
"""
from pydantic import BaseModel, Field

from app.ai import gemini
from app.ai.common import AIError
from app.ai.languages import get_language
from app.models import Bilingual, Block, BlockType

PROMPT = """You copy one page of a school textbook so that it can be read aloud. The page is in {language}.

Split the page into blocks, in the order a person would read them. Leave nothing out.
Each block has a type:
- "text": a heading, paragraph, caption, list or page footer
- "figure": a graph, diagram, drawing, map or photo
- "table": a table. Copy its cells row by row.
- "question": only a real exercise or exam question that stands on its own, for example a numbered question or one with
  options to choose from. Keep each question together with its options.
  A paragraph that explains something is "text", even if it has a question in it or ends with one.

For text, table and question blocks:
- "text" is exactly what is printed, in the language it is printed in. Do not shorten, explain or translate.
- Copy the spelling letter by letter, with every vowel sign and every joined letter as printed. Textbooks have spelling
  mistakes: keep them. Never change a word to the usual or correct spelling. Before you answer, compare each word with the page.
- "en" is a simple English version.

For figure blocks:
- Say only what KIND of thing it is, in a few words, for example "distance-time graph" or "photo of a plant".
  "text" says it in {language}, "en" says it in English.
- Never say what the figure shows: no values, no results, no labels, no colours.
- Words printed inside a figure belong to the figure. Do not copy them and do not make a block for them.

"box_2d" is the place of the block on the page: [ymin, xmin, ymax, xmax], normalized to 0-1000."""


class ReadBlock(BaseModel):
    type: BlockType
    text: str = Field(min_length=1)
    en: str = Field(min_length=1)
    box_2d: list[int] = Field(min_length=4, max_length=4, description="[ymin, xmin, ymax, xmax] normalized to 0-1000")


class ReaderAnswer(BaseModel):
    blocks: list[ReadBlock]


def read_page(image: bytes, language: str) -> list[Block]:
    """language is a code from languages.py."""
    prompt = PROMPT.format(language=get_language(language).english_name)
    found = gemini.ask(prompt, image, schema=ReaderAnswer, eyes_only=True).blocks
    if not found:
        raise AIError("The Reader found nothing on this page. Is it blank?")
    return [
        Block(id=f"b{number}", type=block.type, order=number, box=_to_box(block.box_2d),
              content=Bilingual(text=block.text, en=block.en))
        for number, block in enumerate(found, start=1)
    ]


def _to_box(box_2d: list[int]) -> tuple[float, float, float, float]:
    """Gemini says y first and counts to 1000. We say x first and count to 1."""
    y0, x0, y1, x1 = (min(max(value, 0), 1000) / 1000 for value in box_2d)
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
