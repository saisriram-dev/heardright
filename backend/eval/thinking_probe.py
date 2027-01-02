"""Does the Listener model really think? Run it from backend/:

    python -m eval.thinking_probe

It starts at once and makes at most 4 small Sarvam calls. The bus timetable is made up, so this is not a score.
Way A is the request sarvam.py sends now. Way B is the same request and the same prompt, but without response_format.
Saved answers are not used and none are written. A busy service is not asked again, so 4 is really the most.
"""
import sys
from unittest import mock

from pydantic import BaseModel, ValidationError

from app.ai import sarvam, spend
from app.ai.common import AIError
from app.ai.languages import get_language
from app.models import Bilingual, Question
from app.pipeline.check_exam import answer_sheet, as_text
from app.pipeline.listen import FIVE_LETTERS, NOT_SAID, PROMPT
from app.pipeline.write_exam import LETTERS
from app.settings import settings

WAYS = ("A", "B", "A", "B")
LANGUAGE = "te"
# Made up. Buses 1, 2 and 3 take 45, 70 and 35 minutes.
TIMETABLE = ("బస్సు వేళలు. మొదటి బస్సు ఉదయం 7:40కి బయలుదేరి 8:25కి చేరుతుంది. రెండవ బస్సు ఉదయం 9:10కి బయలుదేరి 10:20కి చేరుతుంది. "
             "మూడవ బస్సు ఉదయం 11:30కి బయలుదేరి మధ్యాహ్నం 12:05కి చేరుతుంది.")
# Question, 4 options, place of the right one.
EXAM = [
    ("రెండవ బస్సు ఎన్ని గంటలకు బయలుదేరుతుంది?", ("7:40", "8:25", "9:10", "11:30"), 2),
    ("మొదటి బస్సు ప్రయాణానికి ఎన్ని నిమిషాలు పడుతుంది?", ("35", "45", "50", "70"), 1),
    ("ఏ బస్సు ప్రయాణానికి అన్నిటికంటే తక్కువ సమయం పడుతుంది?", ("మొదటి బస్సు", "రెండవ బస్సు", "మూడవ బస్సు", "అన్నిటికీ ఒకే సమయం"), 2),
]
QUESTIONS = [Question(id=f"q{n}", ask=Bilingual(text=ask), options=[Bilingual(text=option) for option in options],
                      answer=answer, about="b1", kind="text", written_by="ai", kept=True)
             for n, (ask, options, answer) in enumerate(EXAM, 1)]
SHEET = answer_sheet("ListenerAnswer", QUESTIONS, *FIVE_LETTERS)
ONLY_JSON = ('\n\nAnswer with only a JSON object that gives one letter for each question, and no other words. '
             'Its shape: {"q1": "<letter>", "q2": "<letter>", "q3": "<letter>"}')


def make_prompt() -> str:
    """The Listener's own prompt around the timetable. Both ways get exactly these words."""
    language = get_language(LANGUAGE)
    fifth = f"\n{FIVE_LETTERS[NOT_SAID]}. {language.lesson_doesnt_say}"
    exam = "\n\n".join(as_text(question, range(4)) + fifth for question in QUESTIONS)
    return PROMPT.format(language=language.english_name, heard=TIMETABLE, exam=exam) + ONLY_JSON


def send(way: str) -> dict:
    """One request, built, budget-checked and counted by sarvam.py itself. Gives back Sarvam's whole reply."""
    replies = []

    def post(path: str, payload: dict) -> dict:
        if way == "B":
            payload = {name: value for name, value in payload.items() if name != "response_format"}
        replies.append(sarvam._post_once(path, payload))
        return replies[0]

    with mock.patch.object(sarvam, "post", post):
        try:
            sarvam._chat(settings.listener_model, make_prompt(), SHEET)
        except AIError:
            # Out of tokens is a result we want to see. Everything else stops the probe.
            if not replies or replies[0]["choices"][0].get("finish_reason") != "length":
                raise
    return replies[0]


def read_sheet(content: str) -> tuple[BaseModel | None, str]:
    """The answers, and whether the JSON fits. Some models put ``` marks around JSON, which our real code would refuse."""
    bare = content.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    for text, fits in ((content, "yes"), (bare, "only without the ``` marks")):
        try:
            return SHEET.model_validate_json(text), fits
        except ValidationError:
            pass
    return None, "no"


def line(way: str, reply: dict) -> str:
    choice = reply["choices"][0]
    message = choice["message"]
    sheet, fits = read_sheet(message.get("content") or "")
    right = "Not measured" if sheet is None else \
        f"{sum(getattr(sheet, q.id) == LETTERS[q.answer] for q in QUESTIONS)} of {len(QUESTIONS)}"
    return (f"{way} | finish_reason: {choice.get('finish_reason')} | completion_tokens: {reply['usage']['completion_tokens']} | "
            f"reasoning_content length: {len(message.get('reasoning_content') or '')} | JSON fits: {fits} | right: {right}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if settings.cache_only:
        print("Stopped: CACHE_ONLY=1, and this probe needs new calls. No AI was called.")
        return 1
    if not settings.listener_model:
        print("PROBLEM: LISTENER_MODEL is missing. Add it to backend/.env. No AI was called.")
        return 1
    print(f"Thinking probe, made-up timetable, not a score. {settings.listener_model}, "
          f"reasoning_effort {sarvam.REASONING_EFFORT}, max_tokens {sarvam.MAX_TOKENS}")
    print("A = with response_format, as now. B = without it.\n")
    try:
        for way in WAYS:
            print(line(way, send(way)), flush=True)
        print(f"\n{spend.summary()}")
    except AIError as error:
        print(f"\nPROBLEM: {error}\nStopped. No more calls are made.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
