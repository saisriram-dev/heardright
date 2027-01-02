"""Gemini has a small daily limit, so few requests may be sent. Pretend AI only."""
import threading
from types import SimpleNamespace

import pytest

from app.ai import calls, gemini
from app.ai.common import AIError
from app.pipeline import run
from tests.test_ai import BAD, DAY_USED_UP, GOOD, OVERLOADED, Pick, use_gemini  # noqa: F401
from tests.test_run import go, jobs, use  # noqa: F401


def ask(prompt="Q"):
    return gemini.ask(prompt, schema=Pick, eyes_only=True)


@pytest.mark.parametrize("replies, sent", [
    ([OVERLOADED] * 9, 3),                 # busy all the time
    ([BAD] * 9, 2),                        # always the wrong shape
    ([OVERLOADED, BAD, OVERLOADED, GOOD], 3),
    ([OVERLOADED, OVERLOADED, BAD, GOOD], 3),
])
def test_one_call_is_retried_at_most_twice(use_gemini, waits, replies, sent):
    fake = use_gemini(*replies)
    with pytest.raises(AIError):
        ask()
    assert len(fake.calls) == sent


def test_the_second_retry_can_still_work(use_gemini, waits):
    fake = use_gemini(OVERLOADED, BAD, GOOD)
    assert ask() == Pick(choice=2)
    assert len(fake.calls) == 3


def test_the_daily_limit_stops_at_once(use_gemini, waits):
    fake = use_gemini(DAY_USED_UP, GOOD, GOOD)
    for prompt in ("Q1", "Q2"):  # the second question is not even sent
        with pytest.raises(gemini.EyesUnavailable, match="has used up its daily limit"):
            ask(prompt)
    assert len(fake.calls) == 1 and waits == []


def test_a_run_sends_at_most_12_and_failed_ones_count(use_gemini, waits):
    fake = use_gemini(*[OVERLOADED] * 9, GOOD, GOOD, GOOD, GOOD)
    with calls.one_run():
        for prompt in ("a", "b", "c"):
            with pytest.raises(AIError, match="too busy"):
                ask(prompt)
        for prompt in ("d", "e", "f"):
            ask(prompt)
        with pytest.raises(calls.TooManyRequests, match="at most 12"):
            ask("g")
        ask("d")  # a saved answer is still fine
    assert len(fake.calls) == 12
    with calls.one_run():
        ask("g")  # the next run starts again from zero


def test_a_script_without_one_run_is_limited_too(use_gemini):
    fake = use_gemini(*[GOOD] * 20)
    with pytest.raises(calls.TooManyRequests):
        for number in range(20):
            ask(str(number))
    assert len(fake.calls) == 12


def test_two_runs_at_the_same_time_are_counted_apart(use_gemini):
    use_gemini(*[GOOD] * 24)
    together, problems = threading.Barrier(2), []

    def one(name):
        try:
            with calls.one_run():
                for number in range(12):
                    together.wait(5)
                    ask(f"{name}{number}")
        except Exception as error:
            problems.append(error)
    threads = [threading.Thread(target=one, args=(name,)) for name in "ab"]
    [thread.start() for thread in threads], [thread.join() for thread in threads]
    assert problems == [] and calls.requests["eyes-model"] == 24


def test_a_run_that_hits_the_limit_keeps_its_steps(use, monkeypatch):
    ai = use()
    monkeypatch.setattr(calls, "MOST_EYES_PER_RUN", 3)  # the Describer is the fourth
    done = go()
    assert done.state == "failed" and "at most 3 requests" in done.error and "is saved" in done.error
    assert [step.state for step in done.steps][:5] == ["done"] * 4 + ["failed"] and len(ai.eyes) == 3
    assert go().state == "done"
    assert jobs(ai.eyes) == ["ReaderAnswer", "ExaminerAnswer", "SightedCheckerAnswer", "DescriberAnswer"]


# What the screen says when Google is busy

def google_error(status, message):
    """Like the SDK: the whole answer is in the text, and the same as a dict in "body"."""
    body = {"error": {"message": message, "code": "some_code"}}
    error = Exception(f"Error code: {status} - {body}")
    error.status_code, error.body = status, body
    return error


@pytest.mark.parametrize("status, message, shown", [
    (503, "The model is overloaded. Please try again later.", "503: The model is overloaded. Please try again later."),
    (429, "Too many requests for key gemini-secret", "429: Too many requests for key ****"),
    (429, "x" * 190 + " gemini-secret", "429: " + "x" * 190 + " ****"),  # the key is hidden before the text is cut
    (503, "key=AIzaSy" + "a" * 33 + " " + "long " * 99, "503: key=**** long long"),
])
def test_busy_shows_the_real_status_and_googles_reason(use_gemini, waits, caplog, status, message, shown):
    use_gemini(*[google_error(status, message)] * 3)
    with pytest.raises(gemini.EyesUnavailable) as caught:
        ask()
    for words in (caplog.text, str(caught.value)):
        assert shown in words and "some_code" not in words
        assert "gemini-secret" not in words and "AIza" not in words
    assert "Gemini is busy (" in caplog.text and len(str(caught.value)) < 420


def test_the_daily_limit_shows_googles_reason_too(use_gemini, waits):
    use_gemini(google_error(429, "Quota exceeded: requests per day, limit 20"))
    with pytest.raises(gemini.EyesUnavailable, match=r"daily limit \(429: Quota exceeded: requests per day, limit 20\)"):
        ask()
