"""The rules for a fair exam that plain code can check. No AI in this file."""
import re

from app.models import Block, Question

MIN_FACTS = 5          # every kept question tests its own fact, so this is also the fewest kept questions
MIN_NEED_FIGURE = 4

_COLOURS = "red|blue|green|yellow|orange|purple|violet|pink|brown|black|white|gr[ae]y"
_STYLE = rf"(?:thick|thin|solid|broken|bold|faint|dark|light|{_COLOURS})(?:er|est)?"
_LINE = r"(?:line|curve|graph|plot)s?"
_LINE_WORD = re.compile(rf"\b{_LINE}\b")
_ALWAYS = re.compile(r"\b(?:dashed|dashes|dash(?: and)? dot\w*|dot(?: and)? dash|dotted|colou?r\w*)\b")
_STYLED_LINE = re.compile(
    rf"\b{_STYLE} (?:(?:straight|horizontal|vertical|sloping|slanting|curved|flat) )?(?:line|curve)s?\b"
    rf"|\b(?:line|curve)s?\b.*\b(?:is|are|drawn|shown|marked|printed|indicated)(?: (?:in|as|with|by))?(?: an?)? {_STYLE}\b")
_ONLY_A_STYLE = re.compile(rf"(?:(?:an?|the|in) )?{_STYLE}(?: {_STYLE})?")


def about_drawing(question: Question) -> bool:
    """True if the question is about how a line is drawn. It reads the English twin, so it works for every language."""
    ask, *options = (_plain(words.en) for words in (question.ask, *question.options))
    return (any(_STYLED_LINE.search(words) for words in (ask, *options))
            or bool(_LINE_WORD.search(" ".join((ask, *options)))) and any(_ALWAYS.search(words) for words in (ask, *options))
            or bool(_LINE_WORD.search(ask)) and any(_ONLY_A_STYLE.fullmatch(words) for words in options))


def _plain(words: str) -> str:
    """Small letters and single spaces. A stray mark inside a word goes away: a real answer once said "Das.hed line"."""
    joined = re.sub(r"(?<=[a-z])[^\sa-z/,-](?=[a-z])", "", words.lower())
    return " ".join(re.findall(r"[a-z0-9]+", joined))


def needs_figure(question: Question, blocks: list[Block]) -> bool:
    figures = {block.id for block in blocks if block.type == "figure"}
    return question.about in figures and question.kind != "text"


def why_too_weak(exam: list[Question], blocks: list[Block]) -> str | None:
    """None = good enough. Otherwise the reason in plain words: this page must not get a score."""
    kept = [question for question in exam if question.kept]
    with_figure = sum(needs_figure(question, blocks) for question in kept)
    if len(kept) >= MIN_FACTS and with_figure >= MIN_NEED_FIGURE:
        return None
    return (f"exam too weak. Different facts kept: {len(kept)}, at least {MIN_FACTS} needed. "
            f"Questions that need the figure: {with_figure}, at least {MIN_NEED_FIGURE} needed.")
