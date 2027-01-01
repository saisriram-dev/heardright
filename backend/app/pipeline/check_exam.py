"""Throws out bad questions before any student meets them.

Job: Sighted checker. Sees the page, not the answer key. Gets it wrong = the question is "unclear".
     In the same call it also says which questions the printed text answers, and which ones test the same fact.
Job: Guesser. Sees only questions and options, no lesson. Gets it right = the question is "guessable".
"""
import random
from typing import Literal, NamedTuple

from pydantic import BaseModel, create_model

from app.ai import gemini, sarvam
from app.ai.languages import get_language
from app.models import Block, Question
from app.pipeline.exam_rules import about_drawing, needs_figure, why_too_weak
from app.pipeline.write_exam import LETTERS, as_line, write_exam

GUESSES = 3
TOO_MANY_RIGHT = 2

SIGHTED_PROMPT = """You are a careful student. You see one page of a {language} school textbook. Answer every question using only this page.
Look closely at the figure: read the labels, the key and the axes before you answer.
For each question give:
- "answer": the letter of the right option. If the page does not clearly show one right option, answer "unclear".
- "needs": what a student needs for the answer. Imagine that every figure is covered and only the printed text below is left.
  If that text says the answer, or the answer follows from it, give the id of the text block that helps most.
  If not, answer "figure".
- "repeats": the id of another question that tests the same fact, or "none". Two questions test the same fact if a student
  who knows the answer to one also knows the answer to the other, even if the words are different or the question is turned
  around. If there are several, give the first one. For the first question about a fact, answer "none".

The printed text of the page:
{texts}{earlier}

The questions:

{exam}"""

SIGHTED_EARLIER = """

Earlier questions. Do not answer them, but look for repeats of them too:
{questions}"""

GUESSER_PROMPT = """These exam questions are in {language}. They are about a lesson that you have NOT seen.
Pick your best guess for every question. Use common sense and anything you know. You must always choose one letter.

{exam}"""


class Seen(NamedTuple):
    """What the Sighted checker says about one question."""
    choice: int | None   # the option it chose, None if it could not tell
    text_block: str | None   # the block of printed text that gives the answer, None if the figure is needed
    repeats: str | None  # another question that tests the same fact


def check_exam(image: bytes, blocks: list[Block], questions: list[Question], language: str) -> list[Question]:
    """Gives back every question, with the bad ones marked as dropped. Asks the Examiner for more at most once.

    The exam can still be too weak after that. Ask why_too_weak() before you score the page.
    """
    same: list[tuple[str, str]] = []
    checked = _check(image, blocks, questions, language, [], same)
    if why_too_weak(checked, blocks):
        extra = write_exam(image, blocks, language, earlier=checked)
        checked += _check(image, blocks, extra, language, checked, same)
    return checked


def _check(image: bytes, blocks: list[Block], questions: list[Question], language: str, earlier: list[Question],
           same: list[tuple[str, str]]) -> list[Question]:
    """same = pairs of questions about one fact. The pairs found here are added to it."""
    fair = [question for question in questions if not about_drawing(question)]
    seen = sighted_answers(image, blocks, fair, language, earlier) if fair else {}
    same += [(id, answer.repeats) for id, answer in seen.items() if answer.repeats]
    clear = [question for question in fair if seen[question.id].choice == question.answer]
    right = guesses_right(clear, language) if clear else {}

    fact = _facts([*earlier, *questions], same)
    used = {fact[question.id] for question in earlier if question.kept}
    checked = []
    for question in questions:
        reason = None
        if question.id not in seen:
            reason = "drawing"
        elif question.id not in right:
            reason = "unclear"
        elif right[question.id] >= TOO_MANY_RIGHT:
            reason = "guessable"
        elif fact[question.id] in used:
            reason = "repeat"
        else:
            used.add(fact[question.id])
        changes = {"kept": reason is None, "dropped_because": reason}
        if question.id in seen and seen[question.id].text_block and needs_figure(question, blocks):
            changes |= {"about": seen[question.id].text_block, "kind": "text"}
        checked.append(question.model_copy(update=changes))
    return checked


def _facts(questions: list[Question], same: list[tuple[str, str]]) -> dict[str, str]:
    """Question id -> the name of its fact. If q3 repeats q2 and q2 repeats q1, all three get the same name."""
    fact = {question.id: question.id for question in questions}
    for one, other in same:
        old, new = fact[one], fact[other]
        fact = {id: new if name == old else name for id, name in fact.items()}
    return fact


def sighted_answers(image: bytes, blocks: list[Block], questions: list[Question], language: str,
                    earlier: list[Question] | None = None) -> dict[str, Seen]:
    """One "eyes" call for everything that needs the page: the answers, what each question needs, and the repeats."""
    texts = [block for block in blocks if block.type != "figure"]
    prompt = SIGHTED_PROMPT.format(
        language=get_language(language).english_name,
        texts="\n".join(as_line(id=block.id, text=block.content.text) for block in texts),
        earlier=SIGHTED_EARLIER.format(questions="\n".join(
            as_line(id=q.id, question=q.ask.text, options=[option.text for option in q.options])
            for q in earlier)) if earlier else "",
        exam="\n\n".join(as_text(question, range(4)) for question in questions))
    # One shape for all questions, so the schema stays small.
    shape = create_model(
        "SightedAnswer", answer=(Literal[(*LETTERS, "unclear")], ...),
        needs=(Literal[("figure", *(block.id for block in texts))], ...),
        repeats=(Literal[("none", *(q.id for q in [*(earlier or []), *questions]))], ...))
    sheet = create_model("SightedCheckerAnswer", **{question.id: (shape, ...) for question in questions})
    answer = gemini.ask(prompt, image, schema=sheet, eyes_only=True)
    return {id: Seen(choice=None if found["answer"] == "unclear" else LETTERS.index(found["answer"]),
                     text_block=None if found["needs"] == "figure" else found["needs"],
                     repeats=None if found["repeats"] in ("none", id) else found["repeats"])
            for id, found in answer.model_dump().items()}


def guesses_right(questions: list[Question], language: str) -> dict[str, int]:
    """Question id -> how many of the 3 guesses were right. The Guesser has no lesson: there is no way to pass one in."""
    right = dict.fromkeys((question.id for question in questions), 0)
    for vote in range(GUESSES):
        orders = {question.id: option_order(question, vote) for question in questions}
        exam = "\n\n".join(as_text(question, orders[question.id]) for question in questions)
        prompt = GUESSER_PROMPT.format(language=get_language(language).english_name, exam=exam)
        sheet = sarvam.ask(prompt, answer_sheet("GuesserAnswer", questions, *LETTERS), vote=vote).model_dump()
        for question in questions:
            right[question.id] += orders[question.id][LETTERS.index(sheet[question.id])] == question.answer
    return right


def option_order(question: Question, vote: int) -> list[int]:
    """Every option moves to a new place in each vote. The same every run, so saved answers still fit."""
    order = list(range(4))
    random.Random(question.ask.text).shuffle(order)
    return order[vote:] + order[:vote]


def as_text(question: Question, order) -> str:
    """Only the words a student would see: no answer, no kind, no block, no English."""
    options = [f"{letter}. {question.options[place].text}" for letter, place in zip(LETTERS, order)]
    return "\n".join([f"{question.id}. {question.ask.text}", *options])


def answer_sheet(name: str, questions: list[Question], *allowed: str) -> type[BaseModel]:
    """One box to fill in per question, so no question can be skipped."""
    return create_model(name, **{question.id: (Literal[allowed], ...) for question in questions})
