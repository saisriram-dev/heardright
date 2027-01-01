"""Builds exactly what a screen reader would say. No AI in this file.

We never ask an AI to pretend that it cannot see. We take away what the learner cannot get.
"""
from app.ai.languages import PICTURE_WORD_IN_ENGLISH, get_language
from app.models import Bilingual, Block, Heard


def build_heard(blocks: list[Block], descriptions: dict[str, Bilingual], language: str) -> Heard:
    """descriptions: figure block id -> what is said for it. An empty dict = the lesson as it is today."""
    said = [_say(block, descriptions.get(block.id), language) for block in sorted(blocks, key=lambda block: block.order)]
    return Heard(content=Bilingual(text="\n".join(words.text for words in said),
                                   en="\n".join(words.en for words in said)))


def _say(block: Block, description: Bilingual | None, language: str) -> Bilingual:
    # The content of a figure block is only our own note about it. A screen reader does not have it, so it is never said.
    if block.type != "figure":
        return block.content
    if description and description.text.strip():
        return description
    if block.existing_alt and block.existing_alt.strip():
        return Bilingual(text=block.existing_alt, en=block.existing_alt)  # the file has no English version of it
    return Bilingual(text=get_language(language).picture_word, en=PICTURE_WORD_IN_ENGLISH)
