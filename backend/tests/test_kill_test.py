"""The kill test from start to end, with fake Gemini and Sarvam clients behind the real saving code."""
import json
import re
from types import SimpleNamespace

import pymupdf
import pytest

from app.ai import calls, gemini, sarvam
from app.models import Attempt, Bilingual, Block, Question
from app.pipeline import check_exam, describe, listen, read_page, write_exam
from eval import kill_test


def picture(shade):
    page = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 50), False)
    page.clear_with(shade)
    return page.tobytes("png")


READER = {"blocks": [{"type": "text", "text": "lesson words", "en": "lesson", "box_2d": [0, 0, 200, 1000]},
                     {"type": "figure", "text": "graph", "en": "graph", "box_2d": [200, 0, 1000, 1000]}]}


def examiner(first, count):
    return {"questions": [
        {"ask": {"text": f"ask{n}", "en": f"ask-en{n}"}, "about": "b1" if n == 1 else "b2", "answer": "A",
         "options": [{"text": f"{word}{n}", "en": f"{word}-en{n}"} for word in ("right", "x", "y", "z")],
         "kind": "label", "written_by": "ai"} for n in range(first, first + count)]}


class FakeAI:
    """Answers every job. break_at = the Sarvam call that fails, eyes_limit = "eyes" calls per day, guessed = the Guesser gets everything right."""

    def __init__(self):
        self.gemini, self.sarvam = [], []
        self.break_at, self.eyes_limit, self.guessed = None, None, False
        self.needs, self.repeats = {}, {}  # what the Sighted checker says: question id -> block, or -> the question it repeats
        self.interactions = self

    def create(self, model, input, response_format, **_):
        job = response_format["schema"]["title"]
        assert model == "eyes-model"
        if self.eyes_limit == len(self.gemini):
            error = Exception("limit: 20 requests per day")
            error.status_code = 429
            raise error
        self.gemini.append(job)
        prompt = input[0]["text"]
        if job == "DescriberAnswer":
            assert not re.search(r"ask|right\d", prompt)
        reply = {"ReaderAnswer": lambda: READER,
                 "ExaminerAnswer": lambda: examiner(11, 6) if "already asked" in prompt else examiner(1, 10),
                 "SightedCheckerAnswer": lambda: {
                     id: {"answer": letter, "needs": self.needs.get(id, "figure"), "repeats": self.repeats.get(id, "none")}
                     for id, letter in self.fill(prompt, "right").items()},
                 "DescriberAnswer": lambda: {"text": "THE-FACTS", "en": "the facts"}}[job]()
        return SimpleNamespace(output_text=json.dumps(reply))

    def post(self, path, **sent):
        if self.break_at == len(self.sarvam):
            return SimpleNamespace(status_code=402)
        prompt = sent["json"]["messages"][0]["content"]
        job = "ListenerAnswer" if "<lesson>" in prompt else "GuesserAnswer"
        self.sarvam.append((job, prompt))
        if job == "GuesserAnswer":
            answer = self.fill(prompt, "right" if self.guessed else "x")
        else:  # the Listener knows q1 from the text, and the rest only from the description, except q3
            assert "graph" not in prompt
            answer = self.fill(prompt, "right") | {"q3": "E"} if "THE-FACTS" in prompt else \
                {id: "E" for id in self.fill(prompt, "right")} | {"q1": self.fill(prompt, "right")["q1"]}
        return SimpleNamespace(status_code=200, json=lambda: {
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            "choices": [{"message": {"content": json.dumps(answer)}}]})

    @staticmethod
    def fill(prompt, word):
        return {id: re.search(rf"^{id}\. .*?([A-D])\. {word}\d+$", prompt, re.M | re.S)[1]
                for id in re.findall(r"^(q\d+)\. ask", prompt, re.M)}


@pytest.fixture
def ai(monkeypatch):
    fake = FakeAI()
    monkeypatch.setattr(gemini, "make_client", lambda: fake)
    monkeypatch.setattr(sarvam, "make_client", lambda: fake)
    monkeypatch.setattr(kill_test, "book_page", lambda path, page: picture(page))
    monkeypatch.setattr("sys.stdout.reconfigure", lambda **_: None, raising=False)
    calls.reset()
    return fake


@pytest.fixture
def run(monkeypatch, capsys):
    def go(*pages, typed="go"):
        def type_it(question):
            print(question)
            return typed
        monkeypatch.setattr("builtins.input", type_it)
        monkeypatch.setattr("sys.argv", ["kill_test", "--book", "te", "--pages", *map(str, pages)])
        code = kill_test.main()
        return code, capsys.readouterr().out
    return go


def test_the_table_the_average_and_the_failures(ai, run):
    code, shown = run(83, 85)
    assert code == 0
    assert "| 83 | 10 of 10 | 10 | 90 | +80 |" in shown and "| 85 | 10 of 10 | 10 | 90 | +80 |" in shown
    assert "Average jump: +80.0 points, over 2 of 2 pages" in shown
    assert "Questions that still fail: 2" in shown
    assert "Page 83, q3 (label, needs figure b2): ask-en3" in shown
    assert "did not find the answer in the description" in shown


def test_nothing_is_called_until_you_type_go(ai, run):
    code, shown = run(83, 85, typed="no")
    assert code == 0 and "Stopped. No AI was called." in shown
    assert "page 83: 4 to 6" in shown and "in total: 8 to 12" in shown
    assert ai.gemini == [] and ai.sarvam == []


def test_the_second_run_needs_nothing_new(ai, run):
    _, first = run(83)
    used = len(ai.gemini), len(ai.sarvam)
    assert used == (4, 9)
    _, second = run(83)
    assert (len(ai.gemini), len(ai.sarvam)) == used
    assert "in total: 0" in second
    assert first[first.index("| Page"):first.index("Who answered")] == second[second.index("| Page"):second.index("Who answered")]


@pytest.mark.parametrize("break_at", range(9))
def test_a_stopped_run_carries_on_without_paying_again(ai, run, break_at):
    ai.break_at = break_at
    code, shown = run(83)
    assert code == 1 and "PROBLEM: Sarvam credits are finished" in shown
    assert "| 83 | Not measured |" in shown and "Average jump: Not measured" in shown
    ai.break_at = None
    code, shown = run(83)
    assert code == 0 and "+80" in shown
    assert len(ai.gemini) == 4 and len(ai.sarvam) == 9


def test_a_finished_page_is_shown_when_the_next_one_stops(ai, run):
    ai.eyes_limit = 4
    _, shown = run(83, 85)
    assert "used up its daily limit" in shown
    assert "| 83 | 10 of 10 | 10 | 90 | +80 |" in shown and "| 85 | Not measured |" in shown
    assert "over 1 of 2 pages" in shown


def test_no_kept_question_means_no_score_and_no_description(ai, run):
    ai.guessed = True
    _, shown = run(83)
    assert "| 83 | 0 of 16, exam too weak | Not measured | Not measured | Not measured |" in shown
    assert "DescriberAnswer" not in ai.gemini
    assert "in total: 0" in run(83)[1]


def test_the_number_of_eyes_calls_is_right_at_every_point(ai):
    """Stop after every step of a page that needs the extra round, and compare with what was really still used."""
    page, steps = picture(83), []

    def note():
        steps.append((kill_test.eyes_calls_needed(page, "te"), len(ai.gemini)))

    note()
    blocks = read_page.read_page(page, "te")
    note()
    questions = write_exam.write_exam(page, blocks, "te")
    note()
    check_exam.sighted_answers(page, blocks, questions, "te")
    note()
    ai.guessed = True
    check_exam.guesses_right(questions, "te")
    note()
    dropped = [q.model_copy(update={"kept": False, "dropped_because": "guessable"}) for q in questions]
    extra = write_exam.write_exam(page, blocks, "te", earlier=dropped)
    note()
    check_exam.sighted_answers(page, blocks, extra, "te", dropped)
    note()
    ai.guessed = False
    check_exam.guesses_right(extra, "te")
    note()
    describe.describe_figures(page, blocks, "te", 8)
    note()
    total = len(ai.gemini)
    assert total == 6
    for (fewest, most), used in steps:
        assert fewest <= total - used <= most
    assert [need for need, _ in steps] == [(4, 6), (3, 5), (2, 4), (1, 3), (2, 3), (1, 2), (0, 1), (1, 1), (0, 0)]


@pytest.mark.parametrize("needs, repeats, kept, words", [
    ({}, {f"q{n}": "q2" for n in range(3, 17)}, "2 of 16", "Different facts kept: 2, at least 5 needed"),
    ({f"q{n}": "b1" for n in range(4, 17)}, {}, "16 of 16", "Questions that need the figure: 2, at least 4 needed"),
])
def test_a_page_with_a_weak_exam_is_not_scored(ai, run, needs, repeats, kept, words):
    ai.needs, ai.repeats = needs, repeats
    code, shown = run(83)
    assert code == 0
    assert f"| 83 | {kept}, exam too weak | Not measured | Not measured | Not measured |" in shown
    assert "Page 83: exam too weak." in shown and words in shown and "Average jump: Not measured" in shown
    assert ai.gemini == ["ReaderAnswer"] + ["ExaminerAnswer", "SightedCheckerAnswer"] * 2  # 5 "eyes" calls, no Describer
    assert {job for job, _ in ai.sarvam} == {"GuesserAnswer"}  # the Listener was never asked
    assert "in total: 0" in run(83)[1]


def test_a_weak_page_does_not_change_the_average(ai, run):
    run(83)
    ai.repeats = {f"q{n}": "q1" for n in range(2, 17)}
    _, shown = run(83, 85)
    assert "| 85 | 1 of 16, exam too weak |" in shown
    assert "Average jump: +80.0 points, over 1 of 2 pages" in shown


@pytest.mark.parametrize("before, choices, words", [
    (False, [4, 4, 1], "did not find the answer in the description"),
    (False, [1, 1, 0], "understood something else"),
    (False, [0, 1, 4], "do not agree"),
    (True, [4, 4, 4], "made it worse"),
])
def test_reasons_come_from_the_votes(before, choices, words):
    figure = Block(id="b2", type="figure", order=1, box=(0, 0, 1, 1), content=Bilingual(text="a"))
    question = Question(id="q1", ask=Bilingual(text="a"), options=[Bilingual(text=w) for w in "abcd"], answer=0,
                        about="b2", kind="label", written_by="ai", kept=True,
                        before=Attempt(choices=[0, 0, 0], passed=before), after=Attempt(choices=choices, passed=False))
    assert words in kill_test.likely_reason(question, figure)
    assert listen.NOT_SAID == 4
