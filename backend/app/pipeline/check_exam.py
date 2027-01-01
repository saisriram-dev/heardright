"""Throws out bad questions before any student meets them.

Job: Sighted checker. Sees the page, not the answer key. Gets it wrong = the question is "unclear".
Job: Guesser. Sees only questions and options, no lesson. Gets it right = the question is "guessable".
"""
import random
from typing import Literal

from pydantic import BaseModel, create_model

from app.ai import gemini, sarvam
from app.ai.languages import get_language
from app.models import Block, Question
from app.pipeline.write_exam import LETTERS, write_exam

GUESSES = 3
TOO_MANY_RIGHT = 2
ENOUGH = 5

SIGHTED_PROMPT = """You are a careful student. You see one page of a {language} school textbook. Answer every question using only this page.
Look closely at the figure: read the labels, the key and the axes before you answer.
For each question give the letter of the right option. If the page does not clearly show one right option, answer "unclear".

{exam}"""

GUESSER_PROMPT = """These exam questions are in {language}. They are about a lesson that you have NOT seen.
Pick your best guess for every question. Use common sense and anything you know. You must always choose one letter.

{exam}"""


def check_exam(image: bytes, blocks: list[Block], questions: list[Question], language: str) -> list[Question]:
    """Gives back every question, with the bad ones marked as dropped. Asks the Examiner for more at most once."""
    checked = _check(image, questions, language)
    if sum(question.kept for question in checked) < ENOUGH:
        checked += _check(image, write_exam(image, blocks, language, earlier=checked), language)
    return checked


def _check(image: bytes, questions: list[Question], language: str) -> list[Question]:
    seen = sighted_answers(image, questions, language)
    clear = [question for question in questions if seen[question.id] == question.answer]
    right = guesses_right(clear, language) if clear else {}

    def verdict(question: Question) -> Question:
        reason = None
        if question.id not in right:
            reason = "unclear"
        elif right[question.id] >= TOO_MANY_RIGHT:
            reason = "guessable"
        return question.model_copy(update={"kept": reason is None, "dropped_because": reason})

    return [verdict(question) for question in questions]


def sighted_answers(image: bytes, questions: list[Question], language: str) -> dict[str, int | None]:
    """Question id -> the option the Sighted checker chose, or None if it could not tell."""
    exam = "\n\n".join(_as_text(question, range(4)) for question in questions)
    prompt = SIGHTED_PROMPT.format(language=get_language(language).english_name, exam=exam)
    sheet = _answer_sheet("SightedCheckerAnswer", questions, *LETTERS, "unclear")
    answer = gemini.ask(prompt, image, schema=sheet, eyes_only=True)
    return {id: None if letter == "unclear" else LETTERS.index(letter) for id, letter in answer.model_dump().items()}


def guesses_right(questions: list[Question], language: str) -> dict[str, int]:
    """Question id -> how many of the 3 guesses were right. The Guesser has no lesson: there is no way to pass one in."""
    right = dict.fromkeys((question.id for question in questions), 0)
    for vote in range(GUESSES):
        orders = {question.id: _option_order(question, vote) for question in questions}
        exam = "\n\n".join(_as_text(question, orders[question.id]) for question in questions)
        prompt = GUESSER_PROMPT.format(language=get_language(language).english_name, exam=exam)
        sheet = sarvam.ask(prompt, _answer_sheet("GuesserAnswer", questions, *LETTERS), vote=vote).model_dump()
        for question in questions:
            right[question.id] += orders[question.id][LETTERS.index(sheet[question.id])] == question.answer
    return right


def _option_order(question: Question, vote: int) -> list[int]:
    """Every option moves to a new place in each vote. The same every run, so saved answers still fit."""
    order = list(range(4))
    random.Random(question.ask.text).shuffle(order)
    return order[vote:] + order[:vote]


def _as_text(question: Question, order) -> str:
    """Only the words a student would see: no answer, no kind, no block, no English."""
    options = [f"{letter}. {question.options[place].text}" for letter, place in zip(LETTERS, order)]
    return "\n".join([f"{question.id}. {question.ask.text}", *options])


def _answer_sheet(name: str, questions: list[Question], *allowed: str) -> type[BaseModel]:
    """One box to fill in per question, so no question can be skipped."""
    return create_model(name, **{question.id: (Literal[allowed], ...) for question in questions})
