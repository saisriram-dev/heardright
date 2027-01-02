"""Job: Listener. Answers the exam using only the words a screen reader would say. Text only, never an image."""
from app.ai import sarvam
from app.ai.languages import get_language
from app.models import Attempt, Question
from app.pipeline.check_exam import answer_sheet, as_text, option_order
from app.pipeline.write_exam import LETTERS

VOTES = 3
ENOUGH_RIGHT = 2
NOT_SAID = len(LETTERS)            # 4 in Attempt.choices = "the lesson doesn't say"
FIVE_LETTERS = LETTERS + "E"

PROMPT = """You are a student. A lesson in {language} was read aloud to you. These are all the words you heard:

<lesson>
{heard}
</lesson>

Answer every question using only the words in the lesson above.
- Do not use general knowledge, and do not guess.
- You may work out an answer from what the lesson says: compare, add, subtract, or follow what happens between two times.
- If the answer is not said and cannot be worked out from the words, choose E.

{exam}"""


def listen(heard_text: str, questions: list[Question], language: str) -> dict[str, Attempt]:
    """Question id -> the 3 votes. heard_text is Heard.content.text: the lesson's own language, never the English twin."""
    fifth = f"\n{FIVE_LETTERS[NOT_SAID]}. {get_language(language).lesson_doesnt_say}"
    choices: dict[str, list[int]] = {question.id: [] for question in questions}
    for vote in range(VOTES):
        orders = {question.id: option_order(question, vote) for question in questions}
        exam = "\n\n".join(as_text(question, orders[question.id]) + fifth for question in questions)
        prompt = PROMPT.format(language=get_language(language).english_name, heard=heard_text, exam=exam)
        sheet = sarvam.ask(prompt, answer_sheet("ListenerAnswer", questions, *FIVE_LETTERS), vote=vote).model_dump()
        for question in questions:
            # The fifth option is always last, so it keeps its own number.
            places = [*orders[question.id], NOT_SAID]
            choices[question.id].append(places[FIVE_LETTERS.index(sheet[question.id])])
    return {question.id: Attempt(choices=choices[question.id],
                                 passed=choices[question.id].count(question.answer) >= ENOUGH_RIGHT)
            for question in questions}
