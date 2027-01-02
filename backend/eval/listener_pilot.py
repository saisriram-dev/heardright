"""PILOT on the hand-made sample lesson. It is not a real result. Run it from backend/:

    python -m eval.listener_pilot

The real Guesser and Listener answer the questions in contract/sample_report.json. No Gemini and no voice.
It first says the most Sarvam calls it can make, and starts only after you type go.
It only prints. The scores are never written to a file, so they cannot reach /api/stats.
"""
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from unittest import mock

from app.ai import calls, sarvam, spend
from app.ai.cache import NotSaved
from app.ai.common import AIError
from app.models import Attempt, Question, Report
from app.pipeline.check_exam import GUESSES, TOO_MANY_RIGHT, guesses_right
from app.pipeline.exam_rules import why_too_weak
from app.pipeline.grade import grade
from app.pipeline.heard import build_heard
from app.pipeline.listen import FIVE_LETTERS, VOTES, listen
from app.pipeline.plan import only_saved
from app.settings import REPO_DIR, settings

LABEL = "PILOT, hand-made lesson, not a real result"
SAMPLE = REPO_DIR / "contract" / "sample_report.json"
MOST_SENDS = 12            # every request to Sarvam counts, the retries too
ALL_CALLS = GUESSES + 2 * VOTES
NOT_MEASURED = "Not measured"

# Measured on our 9 saved Guesser calls and the smoke test, 1 January 2027. Only for the "likely" cost.
BYTES_PER_TOKEN = 5
USUAL_TOKENS_OUT = 60
RETRY_BYTES = 1000         # a retry repeats the prompt and adds what was wrong


class TooManySends(AIError):
    """The pilot may not send anything more."""


def load_sample() -> Report:
    """The lesson and its questions. The made-up votes and kept/dropped marks are wiped."""
    sample = Report.model_validate_json(SAMPLE.read_text(encoding="utf-8"))
    clean = {"kept": True, "dropped_because": None, "before": None, "after": None}
    return sample.model_copy(update={"exam": [question.model_copy(update=clean) for question in sample.exam]})


def steps(sample: Report, right: dict[str, int]) -> Iterator[list[Question]]:
    """Gives the exam back after each step: Guesser, Listener before, Listener after. right is filled by the Guesser."""
    right.update(guesses_right(sample.exam, sample.language))
    exam = [question.model_copy(update={"kept": False, "dropped_because": "guessable"})
            if right[question.id] >= TOO_MANY_RIGHT else question for question in sample.exam]
    yield exam
    kept = [question for question in exam if question.kept]
    if not kept:
        return
    descriptions = {fix.block_id: fix.description for fix in sample.fixes}
    for when, said in (("before", {}), ("after", descriptions)):
        attempts = listen(build_heard(sample.blocks, said, sample.language).content.text, kept, sample.language)
        exam = [question.model_copy(update={when: attempts.get(question.id)}) for question in exam]
        yield exam


# Before the start

def calls_needed(sample: Report) -> int:
    """The most new calls, after using saved answers. Never calls an AI."""
    calls.reset()
    with only_saved():
        try:
            for _ in steps(sample, {}):
                pass
            return 0
        except NotSaved:
            return ALL_CALLS - len(calls.answers)


def prompt_sizes(sample: Report) -> list[int]:
    """Bytes of every prompt if no question is dropped. Never calls an AI."""
    sizes = []

    def measure(prompt, schema, vote=0):
        sizes.append(len((prompt + sarvam.json_rule(schema)).encode("utf-8")))
        # Options move in every vote, so always A is right at most once and nothing is dropped.
        return schema(**dict.fromkeys(schema.model_fields, "A"))

    with mock.patch.object(sarvam, "ask", measure):
        for _ in steps(sample, {}):
            pass
    return sizes


def may_start(sample: Report) -> bool:
    needed, sizes, model = calls_needed(sample), prompt_sizes(sample), settings.listener_model
    likely = sum(spend.text_cost(model, size // BYTES_PER_TOKEN, USUAL_TOKENS_OUT) for size in sizes) * needed / ALL_CALLS
    worst = MOST_SENDS * spend.text_cost(model, max(sizes) + RETRY_BYTES, sarvam.MAX_TOKENS) if needed else 0
    print(f"\nSarvam text calls this can make ({model}), after using saved answers: at most {needed}")
    print(f"  Guesser {GUESSES}, Listener before {VOTES}, Listener after {VOTES}, minus the saved ones.")
    print(f"With retries it stops for good at {MOST_SENDS} requests. Gemini calls: 0. Voice calls: 0.")
    print(f"Likely cost: about ₹{likely:.2f}, if these calls are like our earlier ones. It cannot cost more than about ₹{worst:.2f}.")
    print(spend.summary())
    if needed > MOST_SENDS:
        print(f"That is more than {MOST_SENDS}, so it may not start.")
        return False
    try:
        return input("Type go to start, or anything else to stop: ").strip().lower() == "go"
    except EOFError:
        return False


@contextmanager
def at_most(limit: int):
    """Counts every single request to Sarvam, the retries too, and stops before one too many. Gives the list of them."""
    sent, real = [], sarvam._post_once

    def counted(path, payload):
        if len(sent) >= limit:
            raise TooManySends(f"Stopped: this pilot may send at most {limit} requests to Sarvam, and it has sent them all.")
        sent.append(path)
        return real(path, payload)

    with mock.patch.object(sarvam, "_post_once", counted):
        yield sent


# After the run

def _votes(attempt: Attempt | None) -> str:
    return " ".join(FIVE_LETTERS[choice] for choice in attempt.choices) if attempt else NOT_MEASURED


def _passed(attempt: Attempt | None) -> str:
    return ("yes" if attempt.passed else "no") if attempt else NOT_MEASURED


def show(sample: Report, exam: list[Question], right: dict[str, int]) -> None:
    print(f"\n{LABEL}\n")
    print("A to D = the options in the order of the sample file. E = the lesson doesn't say. 2 of 3 right votes = passed.\n")
    print("| Id | Question | Right | Guessed | Votes before | Passed | Votes after | Passed |\n|---|---|---|---|---|---|---|---|")
    for q in exam:
        guessed = (f"{'no' if q.kept else 'YES, dropped'} ({right[q.id]} of {GUESSES} right)" if q.id in right else NOT_MEASURED)
        cells = [_votes(q.before), _passed(q.before), _votes(q.after), _passed(q.after)] if q.kept else ["-"] * 4
        print(f"| {q.id} | {q.ask.en} | {FIVE_LETTERS[q.answer]} | {guessed} | {' | '.join(cells)} |")

    kept = [question for question in exam if question.kept]
    measured = bool(right) and bool(kept) and all(question.before for question in kept)
    scores = grade(exam) if measured else None
    before, after = (scores.before, scores.after) if scores else (None, None)
    print(f"\nQuestions kept: {f'{len(kept)} of {len(exam)}' if right else NOT_MEASURED}")
    print(f"Score before: {NOT_MEASURED if before is None else before}")
    print(f"Score after: {NOT_MEASURED if after is None else after}")
    print(f"Jump: {NOT_MEASURED if after is None else f'{after - before:+d} points'}")
    if right and (weak := why_too_weak(exam, sample.blocks)):
        print(f"Note: a real run would refuse to score this exam: {weak}")
    print("The Sighted checker did not run (no Gemini), so nobody checked the questions against the page.")
    print(f"\n{LABEL}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="  note: %(message)s", stream=sys.stdout)
    print(LABEL)
    try:
        sample = load_sample()
        if not may_start(sample):
            print("Stopped. No AI was called.")
            return 0
    except AIError as error:
        print(f"\nPROBLEM: {error}\nNo AI was called.")
        return 1

    calls.reset()
    exam, right, problem = sample.exam, {}, None
    with at_most(MOST_SENDS) as sent:
        try:
            for exam in steps(sample, right):
                pass
        except AIError as error:
            problem = str(error)
        except KeyboardInterrupt:
            problem = "You stopped the run."
    show(sample, exam, right)
    if problem:
        print(f"\nPROBLEM: {problem}\nThe answers so far are saved. Run the same command again to carry on from here.")
    print(f"\nRequests sent to Sarvam, retries included: {len(sent)} of at most {MOST_SENDS}")
    print(spend.summary())
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(main())
