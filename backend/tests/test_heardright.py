"""The code check for publishers: python -m heardright check demo-course/ --min 80"""
import json

import pytest

from app.ai import sarvam
from app.models import Question
from app.pipeline.check_exam import option_order
from app.settings import settings
from heardright import check
from heardright.check import RUN_LOCALLY, main


def both(text):
    return {"text": text, "en": text}


def lesson(described=True, **changes):
    question = {"options": [both(one) for one in "abcd"], "answer": 0, "about": "b2", "kind": "number", "written_by": "ai", "kept": True}
    return {
        "id": "lesson-one", "language": "te", "class_level": 9,
        "source": {"title": "Book", "credit": "Someone", "licence": "CC BY"},
        "blocks": [{"id": "b1", "type": "text", "order": 1, "box": [0, 0, 1, 1], "content": both("Words.")},
                   {"id": "b2", "type": "figure", "order": 2, "box": [0, 0, 1, 1], "content": both("SECRET NOTE")}],
        "descriptions": [{"block_id": "b2", "description": both("It rises to 5."), "words": 4}] if described else [],
        "exam": [{"id": id, "ask": both(f"Ask {id}?"), **question} for id in ("q1", "q2")], **changes}


@pytest.fixture
def folder(tmp_path):
    course = tmp_path / "course"
    course.mkdir()
    return course


@pytest.fixture
def listener(monkeypatch):
    """Right in every vote when the description is heard, else "the lesson doesn't say"."""
    heard = []

    def ask(prompt, schema, vote=0):
        heard.append(prompt)
        sheet = {}
        for id in schema.model_fields:
            question = Question.model_validate(next(one for one in lesson()["exam"] if one["id"] == id))
            sheet[id] = "ABCD"[option_order(question, vote).index(question.answer)] if "It rises to 5." in prompt else "E"
        return schema.model_validate(sheet)
    monkeypatch.setattr(sarvam, "ask", ask)
    return heard


def put(folder, data, name="one.json"):
    (folder / name).write_text(json.dumps(data), encoding="utf-8")


def test_a_lesson_with_its_description_passes(folder, listener, capsys):
    put(folder, lesson())
    assert main(["check", str(folder), "--min", "80"]) == 0
    said = capsys.readouterr().out
    assert "100" in said and "a person has not approved these descriptions yet: b2" in said
    assert listener and not any("SECRET NOTE" in prompt for prompt in listener)  # the Listener only hears what is said


def test_one_bad_lesson_makes_it_fail_and_names_the_figure(folder, listener, capsys, tmp_path):
    put(folder, lesson())
    put(folder, lesson(described=False, id="bad"), "two.json")
    assert main(["check", str(folder), "--summary", str(tmp_path / "summary.md")]) == 1
    assert "no description, broke 2 of 2 questions: q1, q2" in capsys.readouterr().out
    words = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "| bad | Telugu | 0 | ❌ fail |" in words and "| lesson-one | Telugu | 100 | ✅ pass |" in words


def test_a_missing_answer_fails_with_cache_only(folder, monkeypatch, capsys):
    monkeypatch.setattr(settings, "cache_only", True)
    put(folder, lesson())
    assert main(["check", str(folder)]) == 1
    assert RUN_LOCALLY in capsys.readouterr().out


@pytest.mark.parametrize("bad", [
    {"exam": []}, {"blocks": []}, {"source": {"title": "Book"}}, {"language": "xx"},
    {"descriptions": [{"block_id": "b9", "description": both("x"), "words": 1}]}])
def test_a_broken_lesson_file_never_passes(folder, listener, bad):
    put(folder, lesson(**bad))
    assert main(["check", str(folder)]) == 1


def test_an_empty_folder_never_passes(folder):
    assert main(["check", str(folder)]) == 1


def test_words_from_a_lesson_cannot_change_the_summary():
    assert check._cell("a | <b> @me\n[x](y)") == "a \\| &lt;b> &#64;me \\[x\\](y)"
