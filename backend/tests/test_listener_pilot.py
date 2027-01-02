"""The pilot on the sample lesson, with a pretend Sarvam. Nothing here is a real result."""
import json
import re
from types import SimpleNamespace

import pytest

from app import stats
from app.ai import sarvam, spend
from app.settings import settings
from eval import listener_pilot as pilot

SAMPLE = json.loads(pilot.SAMPLE.read_text(encoding="utf-8"))
EXAM = {question["id"]: question for question in SAMPLE["exam"]}
DESCRIPTION = SAMPLE["fixes"][0]["description"]["text"]


class Fake:
    """Guesses q8 right. Hears only q8 from the text, and everything but q7 from the description."""

    def __init__(self):
        self.sent, self.guessable, self.replies = [], {"q8"}, []   # replies: these go out first

    def post(self, path, json):
        prompt = json["messages"][0]["content"]
        job = "ListenerAnswer" if "<lesson>" in prompt else "GuesserAnswer"
        self.sent.append((path, job, prompt))
        if self.replies:
            return self.replies.pop(0)
        return said({id: self.letter(id, job, prompt) for id in re.findall(r"^(q\d+)\. ", prompt, re.M)})

    def letter(self, id, job, prompt):
        if job == "GuesserAnswer":
            knows, other = id in self.guessable, None
        else:
            knows, other = id != "q7" if DESCRIPTION in prompt else id == "q8", "E"
        place = EXAM[id]["answer"]
        if not knows:
            if other:
                return other
            place = (place + 1) % 4
        part = prompt[prompt.index(f"{id}. {EXAM[id]['ask']['text']}"):]
        return re.search(rf"^([A-D])\. {re.escape(EXAM[id]['options'][place]['text'])}$", part, re.M)[1]


def said(answer):
    return SimpleNamespace(status_code=200, text="", json=lambda: {
        "usage": {"prompt_tokens": 500, "completion_tokens": 50},
        "choices": [{"message": {"content": json.dumps(answer)}}]})


BUSY = SimpleNamespace(status_code=429, text="busy")


@pytest.fixture
def ai(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(sarvam, "make_client", lambda: fake)
    return fake


@pytest.fixture
def run(monkeypatch, capsys):
    def go(typed="go"):
        monkeypatch.setattr("builtins.input", lambda _: typed)
        monkeypatch.setattr("sys.stdout.reconfigure", lambda **_: None, raising=False)
        code = pilot.main()
        return code, capsys.readouterr().out
    return go


def row(out, id):
    return next(line for line in out.splitlines() if line.startswith(f"| {id} |"))


def test_the_table_and_the_scores(ai, run):
    code, out = run()
    assert code == 0
    assert out.count(pilot.LABEL) == 3
    assert [job for _, job, _ in ai.sent] == ["GuesserAnswer"] * 3 + ["ListenerAnswer"] * 6
    assert {path for path, _, _ in ai.sent} == {"/v1/chat/completions"}
    assert row(out, "q8").endswith("| YES, dropped (3 of 3 right) | - | - | - | - |")
    assert row(out, "q2").endswith("| C | no (0 of 3 right) | E E E | no | C C C | yes |")
    assert row(out, "q7").endswith("| E E E | no | E E E | no |")
    for line in ("Questions kept: 7 of 8", "Score before: 0", "Score after: 86", "Jump: +86 points",
                 "retries included: 9 of at most 12"):
        assert line in out


def test_the_made_up_marks_are_ignored(ai, run):
    """The file says q1 was dropped and q8 was kept. Here the Guesser decides, so it is the other way round."""
    assert not EXAM["q1"]["kept"] and EXAM["q8"]["kept"]
    assert all(q.kept and q.dropped_because is None and q.before is None and q.after is None for q in pilot.load_sample().exam)
    _, out = run()
    assert "| no (0 of 3 right) |" in row(out, "q1") and "dropped" in row(out, "q8")


def test_the_listener_hears_only_what_a_screen_reader_says(ai, run):
    run()
    heard = [prompt for _, job, prompt in ai.sent if job == "ListenerAnswer"]
    assert [DESCRIPTION in prompt for prompt in heard] == [False] * 3 + [True] * 3
    for prompt in heard:
        assert SAMPLE["blocks"][1]["content"]["text"] not in prompt   # our own note about the figure
        assert "q8." not in prompt                                    # dropped
        assert not any(words in prompt for q in EXAM.values() for words in (q["ask"]["en"], *(o["en"] for o in q["options"])))
        assert SAMPLE["fixes"][0]["description"]["en"] not in prompt and SAMPLE["blocks"][0]["content"]["en"] not in prompt


def test_nothing_is_called_until_you_type_go(ai, run):
    code, out = run("no")
    assert code == 0 and not ai.sent
    assert "at most 9" in out and "Likely cost: about ₹" in out and "No AI was called" in out


@pytest.mark.parametrize("busy, calls_done", [(3, 9), (4, 8)])
def test_retries_count_and_the_13th_request_is_never_sent(ai, run, waits, busy, calls_done):
    ai.replies = [BUSY] * busy
    code, out = run()
    assert len(ai.sent) == 12 == busy + calls_done
    assert code == (0 if busy == 3 else 1)
    assert ("Score after: 86" in out) == (busy == 3)
    if busy == 4:
        assert "may send at most 12 requests" in out
        assert "Score before: 0" in out and "Score after: Not measured" in out and "Jump: Not measured" in out


def test_a_second_run_uses_the_saved_answers(ai, run):
    run()
    code, out = run()
    assert code == 0 and len(ai.sent) == 9
    assert "after using saved answers: at most 0" in out and "Jump: +86 points" in out


def test_a_wrong_shape_counts_as_a_request_too(ai, run):
    ai.replies = [said({"q1": "Z"})]
    _, out = run()
    assert "retries included: 10 of at most 12" in out


def test_no_kept_question_means_no_score(ai, run):
    ai.guessable = set(EXAM)
    _, out = run()
    assert len(ai.sent) == 3
    assert "Questions kept: 0 of 8" in out and "Score before: Not measured" in out


def test_a_weak_exam_is_pointed_out(ai, run):
    ai.guessable = {"q1", "q2", "q3", "q4"}
    _, out = run()
    assert "a real run would refuse to score this exam" in out


def test_it_cannot_cost_more_than_it_says(ai, run):
    _, out = run("no")
    worst = float(re.search(r"more than about ₹(\d+\.\d+)", out)[1])
    run()
    longest = max(len(prompt.encode()) for *_, prompt in ai.sent)
    assert worst + 0.005 >= 12 * spend.text_cost(settings.listener_model, longest, sarvam.MAX_TOKENS)


def test_nothing_reaches_the_stats(ai, run):
    run()
    assert not stats.RESULTS_DIR.exists()
    assert stats.read_stats() == stats.Stats()
