"""The rules for a fair exam: no repeats, text or figure, strong enough, nothing about how lines are drawn. Fake AI only."""
import json

import pytest

from app.models import Bilingual, Question
from app.pipeline import exam_rules
from eval import exam_preview
from tests.test_pipeline import BLOCKS, IMAGE, exam, fake_ai, run, written  # noqa: F401  (fake_ai is a fixture)

MORE = {"questions": [written(n) for n in range(11, 17)]}


def question(ask, *options, **more):
    words = [*options, "w1", "w2", "w3", "w4"][:4]
    return Question(**{"id": "q1", "ask": Bilingual(text="a", en=ask), "options": [Bilingual(text=w, en=w) for w in words],
                       "answer": 0, "about": "b2", "kind": "label", "written_by": "ai", "kept": True} | more)


def kept(result):
    return [q.id for q in result if q.kept]


# 1. No two kept questions test the same fact

def test_only_one_question_per_fact_is_kept(fake_ai):  # noqa: F811
    log = fake_ai(exam(), repeats={"q4": "q3", "q5": "q4", "q6": "q6"})  # q5 repeats q3 through q4; q6 names itself
    result = run()
    assert kept(result) == ["q1", "q2", "q3", "q6", "q7", "q8", "q9", "q10"]
    assert [q.dropped_because for q in result[3:5]] == ["repeat", "repeat"]
    assert len(log.gemini) == 2


def test_a_repeat_stays_if_the_first_one_was_dropped(fake_ai):  # noqa: F811
    fake_ai(exam(), repeats={"q4": "q3", "q5": "q3"}, guesses=lambda n, vote: "right" if n == 3 else "x")
    result = run()
    assert "q3" not in kept(result) and "q4" in kept(result) and "q5" not in kept(result)


def test_the_extra_round_may_not_repeat_the_first_round(fake_ai):  # noqa: F811
    repeats = {f"q{n}": "q2" for n in range(3, 11)} | {"q11": "q5", "q12": "q1"}  # q11 repeats q2 through q5
    fake_ai(exam(), MORE, repeats=repeats)
    assert kept(run()) == ["q1", "q2", "q13", "q14", "q15", "q16"]


def test_the_extra_round_sees_every_earlier_question(fake_ai):  # noqa: F811
    first = exam()
    first["questions"][9] = written(10, ask={"text": "ask10", "en": "Is the line dashed or dotted?"})
    log = fake_ai(first, MORE, repeats={f"q{n}": "q2" for n in range(3, 9)}, sees=lambda n: None if n == 9 else "right")
    run()
    examiner, checker = log.gemini[2][1], log.gemini[3][1]
    assert "Do not repeat any of them" in examiner
    for n, dropped in {1: "no", 2: "no", 3: "repeat", 8: "repeat", 9: "unclear"}.items():
        assert json.dumps({"question": f"english{n}", "answer": f"en-right{n}", "dropped": dropped}) in examiner
    assert '"Is the line dashed or dotted?"' in examiner and '"dropped": "drawing"' in examiner
    for n in range(1, 11):
        assert f'"question": "ask{n}"' in checker
    assert "en-right" not in checker and '"answer": "right' not in checker and "dropped" not in checker  # still no key


# 2. Answered by the printed text = needs the text

def test_a_question_the_text_answers_is_marked_as_text(fake_ai):  # noqa: F811
    log = fake_ai(exam(), needs={"q3": "b1", "q4": "b1"})
    result = {q.id: q for q in run()}
    for id in ("q3", "q4"):
        assert (result[id].about, result[id].kind, result[id].kept) == ("b1", "text", True)
    assert (result["q5"].about, result["q5"].kind) == ("b2", "label")
    assert "LESSON-WORDS" in log.gemini[1][1]


# 3. At least 5 facts, and 4 that need the figure

@pytest.mark.parametrize("figure, text, good", [(4, 1, True), (5, 0, True), (4, 0, False), (3, 9, False), (0, 0, False)])
def test_how_strong_an_exam_must_be(figure, text, good):
    questions = [question("a")] * figure + [question("a", about="b1", kind="text")] * text + [question("a", kept=False)] * 9
    why = exam_rules.why_too_weak(questions, BLOCKS)
    assert why is None if good else why.startswith("exam too weak.")


def test_too_few_figure_questions_ask_for_more_only_once(fake_ai):  # noqa: F811
    text = {f"q{n}": "b1" for n in range(1, 8)}  # 10 facts, but only 3 need the figure
    log = fake_ai(exam(), MORE, needs=text)
    result = run()
    assert len(log.gemini) == 4 and len(kept(result)) == 16
    assert exam_rules.why_too_weak(result, BLOCKS) is None
    log = fake_ai(exam(), MORE, needs=text | {f"q{n}": "b1" for n in range(8, 17)})
    assert "need the figure: 0, at least 4" in exam_rules.why_too_weak(run(), BLOCKS)
    assert len(log.gemini) == 4


def test_the_preview_says_exam_too_weak(fake_ai, monkeypatch, capsys):  # noqa: F811
    fake_ai(exam(), MORE, repeats={f"q{n}": "q1" for n in range(2, 17)})
    monkeypatch.setattr(exam_preview, "book_page", lambda path, page: IMAGE)
    monkeypatch.setattr(exam_preview, "read_page", lambda image, book: BLOCKS)
    exam_preview.show("te", 83)
    shown = capsys.readouterr().out
    assert "Page 83: exam too weak." in shown and "dropped as repeats 15" in shown


# 4. Nothing about how a line is drawn. The first ones were really written by the Examiner.

@pytest.mark.parametrize("ask, options", [
    ("Which line represents the Rabbit in the graph?", ["Dotted line", "Das.hed line", "Thick line", "Curved line"]),
    ("How is the rabbit's graph line indicated?", ["Broken line", "Dark solid line"]),
    ("How is the tortoise's line indicated?", ["Dash-dot", "Solid"]),
    ("What does the dashed line stand for?", []),
    ("What colour is the line of the tortoise?", ["Red", "Blue"]),
    ("Which animal does the red line stand for?", ["Rabbit", "Tortoise"]),
    ("Whose line is drawn in blue?", ["Rabbit", "Tortoise"]),
    ("Which curve is the thicker one?", ["Thicker", "Thinner"]),
])
def test_questions_about_drawing_are_found(ask, options):
    assert exam_rules.about_drawing(question(ask, *options))


@pytest.mark.parametrize("ask, options", [
    ("How is the AED line shaped?", ["A straight line with a single slope", "A stair-like line", "A curved line", "A vertical line"]),
    ("Which curve in the graph is related to the rabbit?", ["ABCD", "AED", "Both", "Neither"]),
    ("What is the distance at point B in the graph?", ["60 meters", "50 meters"]),
    ("How far did the red car go in the graph?", ["10 km", "20 km"]),
    ("What colour did the litmus paper turn?", ["Red", "Blue"]),
    ("Who won the 100 m dash?", ["The hare", "The tortoise"]),
])
def test_good_questions_are_not_thrown_away(ask, options):
    assert not exam_rules.about_drawing(question(ask, *options))


def test_a_drawing_question_is_dropped_before_any_checker_sees_it(fake_ai):  # noqa: F811
    changed = exam()
    changed["questions"][4] = written(5, ask={"text": "ask5", "en": "Is the line dashed or dotted?"}, written_by="book")
    log = fake_ai(changed)
    result = run()
    assert "q5" not in kept(result) and result[4].dropped_because == "drawing"
    assert "Never ask how a line is drawn" in log.gemini[0][1]
    assert all("ask5" not in prompt for prompt in [log.gemini[1][1], *log.sarvam])
    assert len(log.gemini) == 2  # no extra "eyes" call for it


def test_an_exam_of_only_drawing_questions_still_works(fake_ai):  # noqa: F811
    bad = exam()
    for q in bad["questions"]:
        q["ask"]["en"] = "Is the line dashed or dotted?"
    log = fake_ai(bad, MORE)
    assert len(kept(run())) == 6 and [name for name, *_ in log.gemini] == ["ExaminerAnswer"] * 2 + ["SightedCheckerAnswer"]


# 5. The contract is the same

def test_backend_and_contract_models_are_the_same():
    from app.settings import BACKEND_DIR, REPO_DIR
    assert (BACKEND_DIR / "app" / "models.py").read_text("utf-8") == (REPO_DIR / "contract" / "models.py").read_text("utf-8")
